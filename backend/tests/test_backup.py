import importlib.util
import json
from pathlib import Path

import httpx
import pytest

from doco import db, security, worker
from doco.backup import disk, drive, sync
from doco.config import config

LETTER = b"Dear sir, this is a letter. Date: 04/03/2026"


@pytest.fixture
def mirrors(admin, tmp_path, monkeypatch):
    roots = {name: tmp_path / name for name in ("alpha", "beta")}
    for root in roots.values():
        root.mkdir()
        (root / disk.MARKER).touch()
    monkeypatch.setattr(config, "mirrors", roots)
    return roots


def add(client, data=LETTER, name="hello.txt"):
    doc_id = client.post("/api/documents", files={"files": (name, data, "text/plain")}).json()[0]["id"]
    while worker.run_once():
        pass
    return doc_id


def files(root: Path):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*.txt") if "_originals" not in p.parts)


def test_every_disk_gets_a_readable_copy(admin, mirrors):
    doc_id = add(admin)
    for root in mirrors.values():
        assert files(root) == [f"Sam/2026/Other/2026-03-04 hello [{doc_id}].txt"]
        meta = json.loads(next(root.glob("Sam/**/*.json")).read_text())
        assert meta["owner"] == "Sam" and meta["sha256"]


def test_edits_move_copies_and_deleting_keeps_them(admin, mirrors):
    doc_id = add(admin)
    admin.patch(f"/api/documents/{doc_id}", json={"title": "Landlord letter", "shared": True})
    worker.run_once()
    assert files(mirrors["alpha"]) == [f"Family/2026/Other/2026-03-04 Landlord letter [{doc_id}].txt"]
    admin.delete(f"/api/documents/{doc_id}")
    worker.run_once()
    assert files(mirrors["alpha"]) == [f"Removed/Family/2026/Other/2026-03-04 Landlord letter [{doc_id}].txt"]


def test_an_unmounted_disk_is_left_alone(admin, mirrors):
    (mirrors["beta"] / disk.MARKER).unlink()
    add(admin)
    assert files(mirrors["beta"]) == []
    places = {p["id"]: p for p in admin.get("/api/storage").json()["places"]}
    assert not places["disk:beta"]["available"] and places["disk:alpha"]["copied"] == 1


def test_damaged_copies_are_repaired(admin, mirrors):
    add(admin)
    copy = next(mirrors["alpha"].glob("Sam/**/*.txt"))
    copy.write_bytes(b"bit rot")
    assert sync.verify() == 1
    worker.run_once()
    assert copy.read_bytes() == LETTER


def test_restore_from_a_single_disk(admin, mirrors, tmp_path):
    add(admin)
    sync.snapshots()
    spec = importlib.util.spec_from_file_location("restore", Path(__file__).parents[2] / "scripts/restore.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.restore(mirrors["beta"], tmp_path / "rebuilt") == 1
    assert [p.read_bytes() for p in (tmp_path / "rebuilt/originals").rglob("*.txt")] == [LETTER]


def test_drive_upload(admin, monkeypatch):
    created = []

    def google(request: httpx.Request):
        url = str(request.url)
        if url == drive.TOKEN_URL:
            return httpx.Response(200, json={"access_token": "t"})
        if request.method == "GET":
            return httpx.Response(200, json={"trashed": False})
        if request.method == "PUT":
            return httpx.Response(200, json={"id": f"file{len(created)}"})
        name = json.loads(request.content)["name"]
        created.append(name)
        if url.startswith(drive.UPLOAD):
            return httpx.Response(200, headers={"location": "https://upload.test/session"})
        return httpx.Response(200, json={"id": name})

    monkeypatch.setattr(drive, "transport", httpx.MockTransport(google))
    db.insert("drive_accounts", email="a@b.c", refresh_token=security.seal("r"), created_at=db.now())
    add(admin)
    assert created[:4] == ["DOCO", "Sam", "2026", "Other"]
    assert [n.rsplit(".", 1)[1] for n in created[4:6]] == ["txt", "json"]
    # The first copies are followed straight away by a database snapshot.
    assert created[-1].startswith("doco-") and created[-1].endswith(".db")


def test_members_cannot_see_storage(member):
    assert member.get("/api/storage").status_code == 403
