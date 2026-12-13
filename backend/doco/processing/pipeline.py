"""Read a newly added document and file it."""
import json
import logging
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import img2pdf
import pypdfium2 as pdfium

from .. import db, library
from ..ai import service as ai
from ..backup import disk
from ..config import config
from . import classify, scanner

log = logging.getLogger("doco.pipeline")
# PDFium is not thread safe.
pdf_lock = threading.Lock()
MAX_PAGES_OF_TEXT = 200


def pdf_text(path: Path) -> tuple[str, int]:
    with pdf_lock:
        pdf = pdfium.PdfDocument(path)
        try:
            chunks = []
            for i in range(min(len(pdf), MAX_PAGES_OF_TEXT)):
                chunks.append(pdf[i].get_textpage().get_text_bounded())
            return "\n".join(chunks).replace("\r", "").strip(), len(pdf)
        finally:
            pdf.close()


def ocr(source: Path, target: Path) -> str:
    """Make a searchable PDF. Returns a warning, or an empty string."""
    if not shutil.which("ocrmypdf"):
        return "Text recognition isn't installed."
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "out.pdf"
        run = subprocess.run(
            ["ocrmypdf", "--skip-text", "--rotate-pages", "--deskew", "--optimize", "1",
             "--output-type", "pdf", "-l", config.ocr_langs, str(source), str(out)],
            capture_output=True, text=True, timeout=900,
        )
        if run.returncode != 0 or not out.exists():
            log.warning("ocrmypdf failed (%s): %s", run.returncode, run.stderr[-1500:])
            if run.returncode == 8:
                return "This PDF is password protected, so its text can't be read."
            return "The text in this document couldn't be read."
        shutil.move(out, target)
    disk.remember_archive(int(target.stem))
    return ""


def extract(doc) -> tuple[str, int, str]:
    """Return (text, page count, warning)."""
    source = library.original_path(doc)
    if doc["mime"] == "text/plain":
        return source.read_text(errors="replace")[:500_000], 1, ""
    target = library.archive_path(doc)
    with tempfile.TemporaryDirectory() as tmp:
        if doc["mime"] != "application/pdf":
            converted = Path(tmp) / "page.pdf"
            image = scanner.load(source.read_bytes(), max_side=3200)
            converted.write_bytes(img2pdf.convert(scanner.encode(image, 92)))
            source = converted
            warning = ocr(source, target)
            if warning:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(source, target)
                disk.remember_archive(doc["id"])
        else:
            warning = ocr(source, target)
    readable = target if target.exists() else source
    try:
        text, pages = pdf_text(readable)
    except pdfium.PdfiumError:
        return "", 0, warning or "This PDF couldn't be opened."
    # Signed PDFs can't be rewritten, but their own text is still fine.
    if warning and doc["mime"] == "application/pdf" and text:
        warning = ""
    return text, pages, warning


def sort(doc, text: str) -> dict:
    """Guess the fields with local rules, learning from past corrections."""
    known = [r["correspondent"] for r in db.query(
        "SELECT DISTINCT correspondent FROM documents WHERE owner_id = ? AND id != ? AND correspondent != ''",
        doc["owner_id"], doc["id"])]
    stem = re.sub(r"[_\-]+", " ", Path(doc["original_name"]).stem).strip()
    correspondent = classify.guess_correspondent(text, known)
    doc_type = classify.guess_type(text, stem)
    if correspondent:
        # If someone corrected the type for this sender before, trust that.
        past = db.one(
            "SELECT doc_type FROM documents WHERE owner_id = ? AND correspondent = ? AND id != ? "
            "AND locked LIKE '%\"doc_type\"%' ORDER BY updated_at DESC LIMIT 1",
            doc["owner_id"], correspondent, doc["id"])
        if past:
            doc_type = past["doc_type"]
    doc_date, expiry = classify.guess_dates(text)
    return {
        "title": classify.guess_title(stem, doc_type, library.TYPES[doc_type], correspondent, doc_date),
        "doc_type": doc_type, "correspondent": correspondent, "doc_date": doc_date,
        "expiry_date": expiry, "amount": classify.guess_amount(text),
    }


def process(doc_id: int) -> None:
    doc = db.one("SELECT * FROM documents WHERE id = ?", doc_id)
    if not doc:
        return
    db.update("documents", doc_id, status="processing")
    try:
        text, pages, warning = extract(doc)
        db.update("documents", doc_id, text=text, pages=pages)
        fields = sort(doc, text)
        fields["sorted_by"] = "rules"
        apply(doc_id, fields)
        try:
            better = ai.sort(doc, text)
            if better:
                apply(doc_id, {**better[0], "sorted_by": better[1]})
        except Exception as exc:
            # The rule based result stands; AI is only ever a bonus.
            log.warning("AI sorting failed for document %s: %s", doc_id, exc)
        db.update("documents", doc_id, status="failed" if warning else "ready", error=warning)
    except Exception:
        log.exception("Could not process document %s", doc_id)
        db.update("documents", doc_id, status="failed", error="Something went wrong while reading this.")


def apply(doc_id: int, fields: dict) -> None:
    """Write sorted fields, leaving anything a person has set."""
    row = db.one("SELECT locked FROM documents WHERE id = ?", doc_id)
    if not row:
        return
    locked = set(json.loads(row["locked"]))
    changes = {k: v for k, v in fields.items() if k not in locked and v not in (None, "")}
    if "tags" in changes:
        changes["tags"] = json.dumps(changes["tags"])
    db.update("documents", doc_id, **changes, updated_at=db.now())
