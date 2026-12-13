"""Copies on other disks."""
import hashlib
import shutil
import sqlite3
from datetime import date
from pathlib import Path

from .. import db, library
from ..config import config

# Must exist at the top of each target. Without it we assume the disk isn't
# mounted, and refuse to quietly fill up the system drive instead.
MARKER = ".doco-volume"
SNAPSHOTS_KEPT = 30


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def available(root: Path) -> bool:
    return (root / MARKER).is_file()


def copy_verified(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name[:100] + ".part")
    shutil.copyfile(source, part)
    if file_hash(part) != file_hash(source):
        part.unlink(missing_ok=True)
        raise OSError("The copy doesn't match the original.")
    part.replace(target)


def remember_archive(doc_id: int) -> None:
    """Note what a searchable PDF looked like, so later damage can be told apart."""
    db.set_setting(f"archive_sha:{doc_id}", file_hash(config.archive / f"{doc_id}.pdf"))


def check_source(doc) -> None:
    """Refuse to copy a damaged main file over copies that may still be good."""
    source = library.best_file(doc)
    original = source == library.original_path(doc)
    expected = doc["sha256"] if original else db.get_setting(f"archive_sha:{doc['id']}")
    if expected and file_hash(source) != expected:
        raise OSError("The main copy is damaged, so the backups were left as they are.")


def original_copy(root: Path, doc) -> Path:
    return root / "_originals" / doc["sha256"][:2] / library.original_path(doc).name


def put(root: Path, doc, relative: str, sidecar: bytes, previous: str | None) -> None:
    target = root / relative
    check_source(doc)
    copy_verified(library.best_file(doc), target)
    target.with_suffix(".json").write_bytes(sidecar)
    original = original_copy(root, doc)
    if not original.exists() or file_hash(original) != doc["sha256"]:
        if file_hash(library.original_path(doc)) != doc["sha256"]:
            raise OSError("The main copy is damaged, so the backups were left as they are.")
        copy_verified(library.original_path(doc), original)
    if previous and previous != relative:
        old = root / previous
        old.unlink(missing_ok=True)
        old.with_suffix(".json").unlink(missing_ok=True)
        _prune(old.parent, root)


def _prune(folder: Path, root: Path) -> None:
    while folder != root and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def intact(root: Path, doc, relative: str) -> bool:
    """Re-read a copy from disk and compare it with what it should be."""
    target, original = root / relative, original_copy(root, doc)
    source = library.best_file(doc)
    return (target.is_file() and original.is_file() and source.is_file()
            and file_hash(target) == file_hash(source) and file_hash(original) == doc["sha256"])


def snapshot_database(destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = config.data_dir / "snapshot.part"
    part.unlink(missing_ok=True)
    target = sqlite3.connect(part)
    try:
        db.connect().backup(target)
        target.execute("DELETE FROM sessions")
        target.commit()
        target.execute("PRAGMA journal_mode=DELETE")
    finally:
        target.close()
    # Plain content copy: NTFS drives don't take Unix permissions.
    staging = destination.with_suffix(".part")
    shutil.copyfile(part, staging)
    staging.replace(destination)
    part.unlink()


def snapshot(root: Path, today: date | None = None) -> None:
    folder = root / "_database"
    snapshot_database(folder / f"doco-{(today or date.today()).isoformat()}.db")
    key = config.data_dir / "secret.key"
    if key.exists():
        shutil.copyfile(key, folder / "secret.key")
    for old in sorted(folder.glob("doco-*.db"))[:-SNAPSHOTS_KEPT]:
        old.unlink()
