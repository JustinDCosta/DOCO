"""Turning phone photos into a clean multi-page PDF."""
import re
import time
import uuid

import img2pdf
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from .. import library
from ..config import config
from ..processing import scanner
from ..security import current_user

router = APIRouter(prefix="/api/scan")


class Page(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    corners: list[list[float]] = Field(min_length=4, max_length=4)
    filter: str = Field("auto", pattern="^(auto|original|grey|bw)$")
    rotate: int = 0


class Finish(BaseModel):
    pages: list[Page] = Field(min_length=1, max_length=60)
    title: str = Field("", max_length=160)
    private: bool = False


def _folder(user):
    path = config.scans / str(user["id"])
    path.mkdir(parents=True, exist_ok=True)
    return path


def _source(user, page_id: str) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{32}", page_id):
        raise HTTPException(404, "That page has expired.")
    path = _folder(user) / f"{page_id}.jpg"
    if not path.exists():
        raise HTTPException(404, "That page has expired. Take the photo again.")
    return path.read_bytes()


def _render(user, page: Page, max_side: int = 2800) -> bytes:
    img = scanner.load(_source(user, page.id), max_side)
    return scanner.encode(scanner.render(img, page.corners, page.filter, page.rotate))


@router.post("/pages", status_code=201)
def add_page(file: UploadFile = File(...), user=Depends(current_user)):
    data = file.file.read(config.max_upload + 1)
    if len(data) > config.max_upload:
        raise HTTPException(413, "That photo is too large.")
    try:
        img = scanner.load(data)
    except Exception:
        raise HTTPException(415, "That doesn't look like a photo.")
    page_id = uuid.uuid4().hex
    (_folder(user) / f"{page_id}.jpg").write_bytes(scanner.encode(img, 93))
    corners = scanner.detect(img)
    return {
        "id": page_id, "width": img.shape[1], "height": img.shape[0],
        "found": corners is not None, "corners": corners or scanner.FULL,
    }


@router.get("/pages/{page_id}")
def source(page_id: str, user=Depends(current_user)):
    return Response(_source(user, page_id), media_type="image/jpeg")


@router.post("/preview")
def preview(page: Page, user=Depends(current_user)):
    return Response(_render(user, page, 1100), media_type="image/jpeg")


@router.post("/finish", status_code=201)
def finish(body: Finish, user=Depends(current_user)):
    images = [_render(user, p) for p in body.pages]
    pdf = img2pdf.convert(images)
    name = f"Scan {time.strftime('%Y-%m-%d %H%M')}.pdf"
    doc_id, duplicate = library.add(user["id"], name, pdf, private=body.private, title=body.title.strip())
    for p in body.pages:
        (_folder(user) / f"{p.id}.jpg").unlink(missing_ok=True)
    return {"id": doc_id, "duplicate": duplicate}


def clear_abandoned(max_age: float = 86400) -> None:
    for path in config.scans.glob("*/*.jpg"):
        if path.stat().st_mtime < time.time() - max_age:
            path.unlink(missing_ok=True)
