"""The library: upload, browse, edit, download."""
import io
import json
import re
from datetime import date, timedelta

import pypdfium2 as pdfium
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator

from .. import db, library
from ..config import config
from ..processing.pipeline import pdf_lock
from ..security import current_user

router = APIRouter(prefix="/api")

# Fields a person can correct. Once corrected, sorting leaves them alone.
EDITABLE = ("title", "doc_type", "correspondent", "doc_date", "expiry_date", "amount", "tags")


class Edit(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=160)
    doc_type: str | None = None
    correspondent: str | None = Field(None, max_length=120)
    doc_date: str | None = None
    expiry_date: str | None = None
    amount: str | None = Field(None, max_length=40)
    tags: list[str] | None = None
    notes: str | None = Field(None, max_length=5000)
    private: bool | None = None

    @field_validator("doc_type")
    @classmethod
    def known_type(cls, v):
        if v is not None and v not in library.TYPES:
            raise ValueError("Unknown document type")
        return v

    @field_validator("doc_date", "expiry_date")
    @classmethod
    def iso_date(cls, v):
        if v:
            date.fromisoformat(v)
        return v


@router.get("/types")
def types():
    return library.TYPES


@router.post("/documents", status_code=201)
def upload(files: list[UploadFile] = File(...), private: bool = Form(False), user=Depends(current_user)):
    if len(files) > 50:
        raise HTTPException(413, "Add up to 50 files at a time. Nothing was added.")
    out = []
    for f in files:
        doc_id, duplicate = library.add(user["id"], f.filename, f.file.read(), private=private)
        out.append({"id": doc_id, "duplicate": duplicate})
    return out


@router.post("/share-target", include_in_schema=False)
def share_target(files: list[UploadFile] = File(...), user=Depends(current_user)):
    """Where "Share to DOCO" from the phone's share sheet lands."""
    added = upload(files, False, user)
    where = f"/documents/{added[0]['id']}" if len(added) == 1 else "/library"
    return RedirectResponse(where, status_code=303)


@router.get("/documents")
def list_documents(q: str = "", type: str = "", owner: int | None = None, year: str = "",
                   trash: bool = False, limit: int = 60, offset: int = 0,
                   user=Depends(current_user)):
    rows, total = library.search(
        user, q=q, doc_type=type, owner=owner, year=year, trash=trash,
        limit=min(max(limit, 1), 200), offset=max(offset, 0),
    )
    return {"total": total, "items": [library.to_dict(r) for r in rows]}


class Folder(BaseModel):
    private: bool


@router.get("/people")
def people(user=Depends(current_user)):
    """Everyone in the family, with how many of their documents you can open."""
    cond, args = library.visible(user)
    counts = {r["owner_id"]: r["n"] for r in db.query(
        f"SELECT d.owner_id, count(*) AS n FROM documents d WHERE {cond} AND d.deleted_at IS NULL "
        "GROUP BY d.owner_id", *args)}
    return [{"id": u["id"], "name": u["name"], "count": counts.get(u["id"], 0)}
            for u in db.query("SELECT id, name FROM users ORDER BY id != ?, created_at", user["id"])]


@router.get("/folders")
def folders(owner: int | None = None, user=Depends(current_user)):
    """One folder per type. You also see your own empty private folders."""
    owner = owner or user["id"]
    cond, args = library.visible(user)
    counts = {r["doc_type"]: r["n"] for r in db.query(
        f"SELECT d.doc_type, count(*) AS n FROM documents d WHERE {cond} AND d.owner_id = ? "
        "AND d.deleted_at IS NULL GROUP BY d.doc_type", *args, owner)}
    closed = library.private_folders(owner) if owner == user["id"] else set()
    return [{"type": t, "count": counts.get(t, 0), "private": t in closed}
            for t in library.TYPES if t in counts or t in closed]


@router.put("/folders/{doc_type}")
def set_folder(doc_type: str, body: Folder, user=Depends(current_user)):
    if doc_type not in library.TYPES:
        raise HTTPException(404, "No such folder.")
    if body.private:
        db.execute("INSERT OR IGNORE INTO private_folders (owner_id, doc_type) VALUES (?, ?)", user["id"], doc_type)
    else:
        db.execute("DELETE FROM private_folders WHERE owner_id = ? AND doc_type = ?", user["id"], doc_type)
    return {"ok": True}


@router.get("/overview")
def overview(user=Depends(current_user)):
    """The home screen: your own documents."""
    cond, args = "d.owner_id = ?", [user["id"]]
    base = f"FROM documents d WHERE {cond} AND d.deleted_at IS NULL"
    soon = (date.today() + timedelta(days=90)).isoformat()
    past = (date.today() - timedelta(days=30)).isoformat()

    def docs(extra: str, *more, order="d.created_at DESC", limit=8):
        rows = db.query(f"SELECT d.* {base} {extra} ORDER BY {order} LIMIT {limit}", *args, *more)
        return [library.to_dict(r) for r in rows]

    return {
        "total": db.one(f"SELECT count(*) AS n {base}", *args)["n"],
        "types": {r["doc_type"]: r["n"] for r in db.query(
            f"SELECT d.doc_type, count(*) AS n {base} GROUP BY d.doc_type", *args)},
        "years": [r["y"] for r in db.query(
            f"SELECT DISTINCT substr(COALESCE(d.doc_date, date(d.created_at, 'unixepoch')), 1, 4) AS y "
            f"{base} ORDER BY y DESC", *args)],
        "expiring": docs("AND d.expiry_date IS NOT NULL AND d.expiry_date BETWEEN ? AND ?",
                         past, soon, order="d.expiry_date"),
        "attention": docs("AND d.status = 'failed'"),
        "processing": db.one(f"SELECT count(*) AS n {base} AND d.status IN ('queued','processing')", *args)["n"],
        "recent": docs(""),
    }


@router.get("/documents/{doc_id}")
def show(doc_id: int, user=Depends(current_user)):
    return library.to_dict(library.get(user, doc_id, trashed=True), full=True)


@router.patch("/documents/{doc_id}")
def edit(doc_id: int, body: Edit, user=Depends(current_user)):
    doc = library.get(user, doc_id, write=True)
    changes = body.model_dump(exclude_unset=True)
    locked = set(json.loads(doc["locked"]))
    locked.update(k for k in changes if k in EDITABLE)
    for key, value in list(changes.items()):
        if key in ("doc_date", "expiry_date"):
            changes[key] = value or None
        elif value is None:
            del changes[key]
    if "tags" in changes:
        changes["tags"] = json.dumps(sorted({t.strip()[:30] for t in changes["tags"] if t.strip()})[:20])
    if "private" in changes:
        changes["private"] = int(changes["private"])
    db.update("documents", doc_id, **changes, locked=json.dumps(sorted(locked)), updated_at=db.now())
    return show(doc_id, user)


@router.delete("/documents/{doc_id}")
def trash(doc_id: int, user=Depends(current_user)):
    library.get(user, doc_id, write=True)
    db.update("documents", doc_id, deleted_at=db.now(), updated_at=db.now())
    return {"ok": True}


@router.post("/documents/{doc_id}/restore")
def restore(doc_id: int, user=Depends(current_user)):
    library.get(user, doc_id, write=True, trashed=True)
    db.update("documents", doc_id, deleted_at=None, updated_at=db.now())
    return {"ok": True}


@router.post("/documents/{doc_id}/reprocess")
def reprocess(doc_id: int, user=Depends(current_user)):
    library.get(user, doc_id, write=True)
    db.update("documents", doc_id, status="queued", error="", updated_at=db.now())
    return {"ok": True}


@router.get("/documents/{doc_id}/file")
def download(doc_id: int, original: bool = False, inline: bool = False, user=Depends(current_user)):
    doc = library.get(user, doc_id, trashed=True)
    path = library.original_path(doc) if original else library.best_file(doc)
    if not path.exists():
        raise HTTPException(404, "The file is missing. Check Storage in settings.")
    name = re.sub(r'[\\/:*?"<>|]+', " ", doc["title"]).strip() + path.suffix
    media = "application/pdf" if path.suffix == ".pdf" else doc["mime"]
    return FileResponse(path, media_type=media, filename=name,
                        content_disposition_type="inline" if inline else "attachment")


@router.get("/documents/{doc_id}/pages/{number}")
def page_image(doc_id: int, number: int, small: bool = False, user=Depends(current_user)):
    """A page as a JPEG, so phones can show documents without a PDF viewer."""
    doc = library.get(user, doc_id, trashed=True)
    path = library.best_file(doc)
    if path.suffix != ".pdf" or not path.exists():
        raise HTTPException(404, "No preview for this document.")
    width = 420 if small else 1400
    cached = config.previews / f"{doc_id}-{number}-{width}-{int(path.stat().st_mtime)}.jpg"
    if not cached.exists():
        with pdf_lock:
            pdf = pdfium.PdfDocument(path)
            try:
                if not 0 <= number < len(pdf):
                    raise HTTPException(404, "No such page.")
                page = pdf[number]
                image = page.render(scale=min(width / page.get_width(), 4)).to_pil()
            finally:
                pdf.close()
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, "JPEG", quality=82)
        cached.write_bytes(buffer.getvalue())
    return Response(cached.read_bytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})
