"""Where a document lives inside a backup. Meant to be read by people."""
import json
import re
from datetime import datetime, timezone
from pathlib import PurePosixPath

from .. import library


def safe(name: str, limit: int = 90) -> str:
    """A file name that also works on NTFS and in Drive."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name)
    cleaned = " ".join(cleaned.split()).strip(". ")
    while len(cleaned.encode()) > limit:
        cleaned = cleaned[:-1].rstrip(". ")
    return cleaned or "Untitled"


def relative_path(doc, owner_name: str) -> str:
    """Sam/2026/Bills/2026-11-04 Electricity [12].pdf"""
    day = doc["doc_date"] or datetime.fromtimestamp(doc["created_at"], timezone.utc).date().isoformat()
    who = "Family" if doc["shared"] else safe(owner_name, 40)
    name = f"{day} {safe(doc['title'])} [{doc['id']}]{library.best_file(doc).suffix}"
    path = PurePosixPath(who) / day[:4] / library.TYPES[doc["doc_type"]] / name
    if doc["deleted_at"]:
        path = PurePosixPath("Removed") / path
    return str(path)


def sidecar(doc, owner_name: str) -> bytes:
    data = library.to_dict(doc, full=True)
    for key in ("status", "error", "sorted_by", "pages"):
        data.pop(key, None)
    data.update(owner=owner_name, sha256=doc["sha256"])
    return json.dumps(data, indent=2, ensure_ascii=False).encode()
