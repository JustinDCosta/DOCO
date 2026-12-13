"""Ways a backup or an upload could quietly lose or mix up documents."""
import importlib.util
import json
import shutil
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from doco import db, library, security, worker
from doco.backup import disk, drive, sync
from doco.config import config
from doco.main import app
from doco.processing import pipeline

from test_backup import LETTER, add, files, mirrors  # noqa: F401


def restorer():
    spec = importlib.util.spec_from_file_location("restore", Path(__file__).parents[2] / "scripts/restore.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_restore_ignores_archives_the_snapshot_does_not_know(admin, mirrors, tmp_path):
    doc_id = add(admin)
    sync.snapshots()
    folder = mirrors["beta"] / "Sam"
    # One file newer than the snapshot, and one left behind by an earlier use of a known id.
    for name, meta in (("newer", {"id": doc_id + 1, "sha256": "a" * 64}),
                       ("reused", {"id": doc_id, "sha256": "b" * 64})):
        (folder / f"{name}.pdf").write_bytes(b"%PDF-someone else")
        (folder / f"{name}.json").write_text(json.dumps(meta))
    assert restorer().restore(mirrors["beta"], tmp_path / "rebuilt") == 1
    assert list((tmp_path / "rebuilt/archive").iterdir()) == []


def test_later_uploads_reach_the_snapshot_the_same_day(admin, mirrors):
    add(admin)
    add(admin, b"A second letter", "second.txt")
    snapshot = next((mirrors["beta"] / "_database").glob("doco-*.db"))
    with sqlite3.connect(snapshot) as database:
        assert database.execute("SELECT count(*) FROM documents").fetchone()[0] == 2


def test_a_damaged_original_does_not_replace_good_copies(admin, mirrors):
    doc_id = add(admin)
    library.original_path(db.one("SELECT * FROM documents WHERE id = ?", doc_id)).write_bytes(b"bit rot")
    sync.verify()
    worker.run_once()
    for root in mirrors.values():
        assert next(root.glob("Sam/**/*.txt")).read_bytes() == LETTER
    places = {p["id"]: p for p in admin.get("/api/storage").json()["places"]}
    assert "damaged" in places["disk:alpha"]["error"]


def scanned(admin, monkeypatch) -> Path:
    """A PDF with a searchable version made by (pretend) text recognition."""
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: name)

    def run(command, **kwargs):
        Path(command[-1]).write_bytes(b"%PDF-searchable")
        return type("Done", (), {"returncode": 0, "stderr": ""})()

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    monkeypatch.setattr(pipeline, "pdf_text", lambda path: ("words", 1))
    doc_id = add(admin, b"%PDF-as uploaded", "scan.pdf")
    return config.archive / f"{doc_id}.pdf"


def test_a_damaged_searchable_pdf_does_not_replace_good_copies(admin, mirrors, monkeypatch):
    archive = scanned(admin, monkeypatch)
    archive.write_bytes(b"%PDF-rot")
    sync.verify()
    worker.run_once()
    for root in mirrors.values():
        assert next(root.glob("Sam/**/*.pdf")).read_bytes() == b"%PDF-searchable"


def test_older_searchable_pdfs_are_remembered_once_copies_agree(admin, mirrors, monkeypatch):
    archive = scanned(admin, monkeypatch)
    db.execute("DELETE FROM settings WHERE key LIKE 'archive_sha:%'")  # read by an earlier version
    sync.verify()
    archive.write_bytes(b"%PDF-rot")
    sync.verify()
    worker.run_once()
    assert next(mirrors["alpha"].glob("Sam/**/*.pdf")).read_bytes() == b"%PDF-searchable"


def test_a_trashed_drive_folder_is_replaced(admin, monkeypatch):
    made, parents, trashed, count = {}, {}, set(), [0]

    def google(request: httpx.Request):
        url = str(request.url)
        if url == drive.TOKEN_URL:
            return httpx.Response(200, json={"access_token": "t"})
        if request.method == "PUT":
            return httpx.Response(200, json={"id": request.url.params["id"]})
        file_id = request.url.path.rsplit("/", 1)[1]
        if request.method == "GET":
            inside = file_id in trashed or parents.get(file_id) in trashed
            return httpx.Response(200, json={"trashed": inside, "parents": [parents.get(file_id)]})
        body = json.loads(request.content)
        if request.method == "POST":
            count[0] += 1
            file_id = f"id{count[0]}"
            parents[file_id] = body["parents"][0]
            made[file_id] = body["name"]
        if url.startswith(drive.UPLOAD):
            return httpx.Response(200, headers={"location": f"https://upload.test/s?id={file_id}"})
        return httpx.Response(200, json={"id": file_id})

    def current():
        return db.one("SELECT remote_id FROM copies WHERE document_id = 1")["remote_id"].split(",")[0]

    monkeypatch.setattr(drive, "transport", httpx.MockTransport(google))
    db.insert("drive_accounts", email="a@b.c", refresh_token=security.seal("r"), created_at=db.now())
    add(admin)
    folder = parents[current()]
    trashed.add(folder)
    add(admin, b"Another letter. Date: 04/03/2026", "again.txt")
    for file_id in (current(), parents[current()]):
        assert file_id not in trashed and parents[file_id] not in trashed
    assert parents[current()] != folder


def test_too_many_files_are_refused_out_loud(admin):
    batch = [("files", (f"{n}.txt", f"note {n}".encode(), "text/plain")) for n in range(51)]
    for path in ("/api/documents", "/api/share-target"):
        res = admin.post(path, files=batch)
        assert res.status_code == 413 and "50" in res.json()["detail"]
    assert admin.get("/api/documents").json()["total"] == 0


def test_an_unmounted_library_stops_the_app_from_starting(tmp_path, monkeypatch):
    """Starting blank would let the next visitor claim the server as admin."""
    monkeypatch.setattr(config, "data_dir", tmp_path / "empty-mountpoint")
    monkeypatch.setattr(config, "require_marker", True)
    monkeypatch.setattr(config, "worker", False)
    config.data_dir.mkdir()
    with pytest.raises(RuntimeError, match="not mounted"), TestClient(app):
        pass
    assert list(config.data_dir.iterdir()) == []

    (config.data_dir / disk.MARKER).touch()
    with TestClient(app) as client:
        assert client.get("/api/session").json()["needs_setup"]


def test_restore_accepts_a_prepared_folder_and_marks_it(admin, mirrors, tmp_path):
    add(admin)
    sync.snapshots()
    target = tmp_path / "rebuilt"
    target.mkdir()
    (target / disk.MARKER).touch()
    assert restorer().restore(mirrors["beta"], target) == 1
    assert (target / disk.MARKER).is_file()

    fresh = tmp_path / "also-rebuilt"
    restorer().restore(mirrors["beta"], fresh)
    assert (fresh / disk.MARKER).is_file()
