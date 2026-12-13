"""Documents: storing files, who can see what, and searching."""
import hashlib
import json
import mimetypes
import re
from pathlib import Path

from fastapi import HTTPException

from . import db
from .config import config

TYPES = {
    "identity": "Identity", "bank": "Banking", "bill": "Bills", "receipt": "Receipts",
    "tax": "Tax", "insurance": "Insurance", "medical": "Medical", "education": "Education",
    "employment": "Work", "legal": "Legal", "property": "Home", "vehicle": "Vehicle",
    "travel": "Travel", "letter": "Letters", "other": "Other",
}

ACCEPTED = {
    "application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png",
    "image/webp": ".webp", "image/heic": ".heic", "image/heif": ".heif",
    "image/tiff": ".tif", "text/plain": ".txt",
}


def sniff(data: bytes, filename: str) -> str:
    """Decide the type from the bytes, not from what the browser claims."""
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"heif", b"msf1"):
        return "image/heic"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    guessed = mimetypes.guess_type(filename)[0]
    if guessed == "text/plain" and b"\x00" not in data[:4096]:
        return "text/plain"
    raise HTTPException(415, f"{filename}: only PDFs, photos and text files can be added.")


def original_path(doc) -> Path:
    return config.originals / doc["sha256"][:2] / (doc["sha256"] + ACCEPTED[doc["mime"]])


def archive_path(doc) -> Path:
    """Searchable PDF made by text recognition, if there is one."""
    return config.archive / f"{doc['id']}.pdf"


def best_file(doc) -> Path:
    pdf = archive_path(doc)
    return pdf if pdf.exists() else original_path(doc)


def add(owner_id: int, filename: str, data: bytes, *, private: bool = False, title: str = "") -> tuple[int, bool]:
    """Store a file. Returns (document id, already_had_it)."""
    if not data:
        raise HTTPException(400, "That file is empty.")
    if len(data) > config.max_upload:
        raise HTTPException(413, "That file is too large.")
    filename = Path(filename or "document").name[:200]
    mime = sniff(data, filename)
    sha = hashlib.sha256(data).hexdigest()

    existing = db.one(
        "SELECT id FROM documents WHERE sha256 = ? AND owner_id = ? AND deleted_at IS NULL", sha, owner_id
    )
    if existing:
        return existing["id"], True

    path = config.originals / sha[:2] / (sha + ACCEPTED[mime])
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)

    stem = re.sub(r"[_\-]+", " ", Path(filename).stem).strip() or "Untitled"
    doc_id = db.insert(
        "documents", owner_id=owner_id, private=int(private), title=(title or stem)[:160],
        original_name=filename, mime=mime, size=len(data), sha256=sha,
        locked=json.dumps(["title"] if title else []), created_at=db.now(), updated_at=db.now(),
    )
    return doc_id, False


def visible(user, alias: str = "d") -> tuple[str, list]:
    """SQL condition limiting rows to what this person may see.

    The family sees each other's documents, except those marked private or kept
    in a private folder. Admins get no exception. Other people's documents only
    appear once filed, because until then we don't know which folder they're in.
    """
    return (
        f"({alias}.owner_id = ? OR ({alias}.private = 0 AND {alias}.deleted_at IS NULL "
        f"AND {alias}.status IN ('ready', 'failed') AND NOT EXISTS (SELECT 1 FROM private_folders p "
        f"WHERE p.owner_id = {alias}.owner_id AND p.doc_type = {alias}.doc_type)))"
    ), [user["id"]]


def private_folders(owner_id: int) -> set[str]:
    return {r["doc_type"] for r in db.query("SELECT doc_type FROM private_folders WHERE owner_id = ?", owner_id)}


def get(user, doc_id: int, *, write: bool = False, trashed: bool = False):
    cond, args = visible(user)
    doc = db.one(f"SELECT * FROM documents d WHERE d.id = ? AND {cond}", doc_id, *args)
    if not doc or (doc["deleted_at"] and not trashed):
        raise HTTPException(404, "That document isn't here.")
    if write and doc["owner_id"] != user["id"]:
        raise HTTPException(403, "Only its owner can change this document.")
    return doc


def to_dict(doc, *, full: bool = False) -> dict:
    out = {
        k: doc[k] for k in (
            "id", "owner_id", "title", "doc_type", "correspondent", "doc_date", "expiry_date",
            "amount", "summary", "mime", "size", "pages", "status", "error", "sorted_by",
            "created_at", "deleted_at",
        )
    }
    out["private"] = bool(doc["private"])
    out["tags"] = json.loads(doc["tags"])
    if full:
        out.update(notes=doc["notes"], text=doc["text"], original_name=doc["original_name"],
                   folder_private=doc["doc_type"] in private_folders(doc["owner_id"]))
    return out


def match_expression(text: str, *, any_word: bool = False) -> str:
    """Turn what someone typed into a safe FTS query with prefix matching."""
    words = re.findall(r"\w+", text, re.UNICODE)[:12]
    return (" OR " if any_word else " ").join(f'"{w}"*' for w in words)


def search(user, *, q: str = "", doc_type: str = "", owner: int | None = None, year: str = "",
           trash: bool = False, limit: int = 60, offset: int = 0):
    cond, args = visible(user)
    where = [cond, "d.deleted_at IS NOT NULL" if trash else "d.deleted_at IS NULL"]
    if trash:
        where.append("d.owner_id = ?")
        args.append(user["id"])
    join, order = "", "COALESCE(d.doc_date, date(d.created_at, 'unixepoch')) DESC, d.id DESC"
    if q.strip():
        expr = match_expression(q)
        if not expr:
            return [], 0
        join = "JOIN documents_fts f ON f.rowid = d.id"
        where.append("documents_fts MATCH ?")
        args.append(expr)
        order = "bm25(documents_fts, 8.0, 5.0, 4.0, 2.0, 2.0, 1.0)"
    if doc_type:
        where.append("d.doc_type = ?")
        args.append(doc_type)
    if owner:
        where.append("d.owner_id = ?")
        args.append(owner)
    if year:
        where.append("substr(COALESCE(d.doc_date, date(d.created_at, 'unixepoch')), 1, 4) = ?")
        args.append(year)
    clause = f"FROM documents d {join} WHERE {' AND '.join(where)}"
    total = db.one(f"SELECT count(*) AS n {clause}", *args)["n"]
    rows = db.query(f"SELECT d.* {clause} ORDER BY {order} LIMIT ? OFFSET ?", *args, limit, offset)
    return rows, total
