#!/usr/bin/env python3
"""Rebuild a DOCO data folder from one of its disk copies.

    python3 scripts/restore.py /mnt/storage1tb/DOCO /path/to/new/data

Nothing in the backup is changed. The target folder must be empty.
"""
import json
import shutil
import sqlite3
import sys
from pathlib import Path


# DOCO won't start on a library folder without this file.
MARKER = ".doco-volume"


def restore(backup: Path, data: Path) -> int:
    snapshots = sorted((backup / "_database").glob("doco-*.db"))
    if not snapshots:
        sys.exit(f"No database snapshot found in {backup / '_database'}")
    if data.exists() and any(p.name != MARKER for p in data.iterdir()):
        sys.exit(f"{data} is not empty. Choose a new folder.")
    (data / "archive").mkdir(parents=True, exist_ok=True)
    (data / MARKER).touch()
    shutil.copyfile(snapshots[-1], data / "doco.db")
    key = backup / "_database" / "secret.key"
    if key.exists():
        shutil.copyfile(key, data / "secret.key")
    shutil.copytree(backup / "_originals", data / "originals")

    database = sqlite3.connect(data / "doco.db")
    restored = 0
    for sidecar in backup.rglob("*.json"):
        pdf = sidecar.with_suffix(".pdf")
        try:
            meta = json.loads(sidecar.read_text())
            doc_id, sha = meta["id"], meta["sha256"]
        except (ValueError, KeyError):
            continue
        # Files newer than the snapshot would attach to whatever reuses their id.
        if not database.execute("SELECT 1 FROM documents WHERE id = ? AND sha256 = ?", (doc_id, sha)).fetchone():
            continue
        if pdf.exists():
            shutil.copyfile(pdf, data / "archive" / f"{doc_id}.pdf")
        restored += 1
    # The new server has no copies yet, so let it make them again.
    database.execute("DELETE FROM copies")
    database.commit()
    database.close()
    return restored


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    count = restore(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"Restored {count} documents into {sys.argv[2]}")
