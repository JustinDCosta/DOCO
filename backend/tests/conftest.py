import pytest
from fastapi.testclient import TestClient

from doco import db
from doco.config import config


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", tmp_path / "data")
    monkeypatch.setattr(config, "mirrors", {})
    monkeypatch.setattr(config, "worker", False)
    config.prepare()
    db.init()
    from doco.main import app

    with TestClient(app) as c:
        yield c


ADMIN = {"name": "Sam", "username": "sam", "password": "correct horse"}


@pytest.fixture
def admin(client):
    assert client.post("/api/setup", json=ADMIN).status_code == 200
    return client


@pytest.fixture
def member(admin):
    """A second client signed in as a non-admin family member."""
    admin.post("/api/family", json={"name": "Riya", "username": "riya", "password": "battery staple"})
    other = TestClient(admin.app)
    assert other.post("/api/login", json={"username": "riya", "password": "battery staple"}).status_code == 200
    return other
