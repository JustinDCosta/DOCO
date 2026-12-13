"""Keep every target in step with the library."""
import hashlib
import logging
from datetime import date

from .. import db, library
from ..config import config
from . import disk, drive, layout

log = logging.getLogger("doco.backup")
RETRY_AFTER = 15 * 60


def targets() -> list[str]:
    return [f"disk:{name}" for name in config.mirrors] + [
        f"drive:{r['id']}" for r in db.query("SELECT id FROM drive_accounts")]


def _documents():
    """Everything that has been read, with the owner's name."""
    return db.query(
        "SELECT d.*, u.name AS owner_name FROM documents d JOIN users u ON u.id = d.owner_id "
        "WHERE d.status IN ('ready', 'failed') ORDER BY d.id")


def signature(doc) -> str:
    source = library.best_file(doc)
    stamp = f"{layout.relative_path(doc, doc['owner_name'])}|{doc['sha256']}|{doc['updated_at']}|{source.stat().st_size}"
    return hashlib.sha1(stamp.encode()).hexdigest()


def pending(target: str) -> list:
    done = {r["document_id"]: r for r in db.query("SELECT * FROM copies WHERE target = ?", target)}
    out = []
    for doc in _documents():
        if not library.best_file(doc).exists():
            continue
        row = done.get(doc["id"])
        if row and row["error"] and db.now() - row["updated_at"] < RETRY_AFTER:
            continue
        if not row or row["error"] or row["signature"] != signature(doc):
            out.append((doc, row))
    return out


def _record(doc_id: int, target: str, path: str, sig: str, remote_id: str = "", error: str = "") -> None:
    db.execute(
        "INSERT INTO copies (document_id, target, path, signature, remote_id, error, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(document_id, target) DO UPDATE SET "
        "path = excluded.path, signature = excluded.signature, remote_id = excluded.remote_id, "
        "error = excluded.error, updated_at = excluded.updated_at",
        doc_id, target, path, sig, remote_id, error, db.now())


def _failed(doc, row, target: str, exc: Exception) -> None:
    log.warning("Copy of document %s to %s failed: %s", doc["id"], target, exc)
    # Keep the old path so the stale file is still cleaned up on retry.
    _record(doc["id"], target, row["path"] if row else "", row["signature"] if row else "",
            row["remote_id"] if row else "", str(exc)[:300])


def _sync_disk(name: str, limit: int) -> int:
    root, target = config.mirrors[name], f"disk:{name}"
    if not disk.available(root):
        return 0
    done = 0
    for doc, row in pending(target)[:limit]:
        path = layout.relative_path(doc, doc["owner_name"])
        try:
            disk.put(root, doc, path, layout.sidecar(doc, doc["owner_name"]), row["path"] if row else None)
            _record(doc["id"], target, path, signature(doc))
            done += 1
        except OSError as exc:
            _failed(doc, row, target, exc)
    return done


def _sync_drive(account_id: int, limit: int) -> int:
    target = f"drive:{account_id}"
    work = pending(target)[:limit]
    account = db.one("SELECT * FROM drive_accounts WHERE id = ?", account_id)
    if not work or not account:
        return 0
    try:
        client = drive.Drive(account)
    except Exception as exc:
        db.update("drive_accounts", account_id, error=str(exc)[:300])
        for doc, row in work:
            _failed(doc, row, target, exc)
        return 0
    done = 0
    try:
        for doc, row in work:
            path = layout.relative_path(doc, doc["owner_name"])
            try:
                disk.check_source(doc)
                ids = (row["remote_id"] if row else "").split(",") + [""]
                file_id = client.upload(path, library.best_file(doc).read_bytes(), ids[0])
                meta_id = client.upload(path.rsplit(".", 1)[0] + ".json",
                                        layout.sidecar(doc, doc["owner_name"]), ids[1])
                _record(doc["id"], target, path, signature(doc), f"{file_id},{meta_id}")
                done += 1
            except Exception as exc:
                _failed(doc, row, target, exc)
        db.update("drive_accounts", account_id, error="")
    finally:
        client.close()
    return done


def run(limit: int = 20) -> int:
    """Copy what's waiting. Returns how many copies were made."""
    done = sum(_sync_disk(name, limit) for name in config.mirrors)
    for account in db.query("SELECT id FROM drive_accounts"):
        done += _sync_drive(account["id"], limit)
    return done


def snapshots(changed: bool = False) -> None:
    """A copy of the database next to the files, on every target.

    Taken daily, and again whenever new copies were just made.
    """
    today = date.today().isoformat()
    if db.one("SELECT 1 FROM documents LIMIT 1") is None:
        return
    if changed:
        # Forgetting today's stamp also means a failed or offline target is retried.
        for target in targets():
            db.set_setting(f"snapshot:{target}", "")
    for name, root in config.mirrors.items():
        key = f"snapshot:disk:{name}"
        if db.get_setting(key) != today and disk.available(root):
            try:
                disk.snapshot(root)
                db.set_setting(key, today)
            except OSError as exc:
                log.warning("Database snapshot to %s failed: %s", name, exc)
    for account in db.query("SELECT * FROM drive_accounts"):
        key = f"snapshot:drive:{account['id']}"
        if db.get_setting(key) == today:
            continue
        local = config.data_dir / "drive-snapshot.db"
        try:
            disk.snapshot_database(local)
            client = drive.Drive(account)
            # One file per weekday, overwritten, so Drive never fills up with them.
            weekday = date.today().strftime("%a").lower()
            slot = f"drive_snapshot:{account['id']}:{weekday}"
            try:
                file_id = client.upload(f"_database/doco-{weekday}.db", local.read_bytes(), db.get_setting(slot))
                db.set_setting(slot, file_id)
            finally:
                client.close()
            db.set_setting(key, today)
        except Exception as exc:
            log.warning("Database snapshot to Drive failed: %s", exc)
        finally:
            local.unlink(missing_ok=True)


def verify() -> int:
    """Re-read every disk copy; queue damaged or missing ones again."""
    repaired = 0
    documents = {d["id"]: d for d in _documents()}
    for name, root in config.mirrors.items():
        if not disk.available(root):
            continue
        for row in db.query("SELECT * FROM copies WHERE target = ? AND error = ''", f"disk:{name}"):
            doc = documents.get(row["document_id"])
            if not doc:
                continue
            if disk.intact(root, doc, row["path"]):
                # Searchable PDFs read by an earlier version have no recorded hash yet.
                source = library.best_file(doc)
                if source != library.original_path(doc) and not db.get_setting(f"archive_sha:{doc['id']}"):
                    disk.remember_archive(doc["id"])
            else:
                db.execute("UPDATE copies SET signature = '' WHERE document_id = ? AND target = ?",
                           row["document_id"], row["target"])
                repaired += 1
    db.set_setting("last_verify", str(db.now()))
    db.set_setting("last_verify_repaired", str(repaired))
    return repaired
