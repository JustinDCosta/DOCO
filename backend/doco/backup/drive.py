"""Google Drive copies, using the narrow drive.file permission.

DOCO can only see files it created itself, never the rest of the Drive.
"""
import base64
import json
import mimetypes
from urllib.parse import urlencode

import httpx

from .. import db, security

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
SCOPE = "openid email https://www.googleapis.com/auth/drive.file"
FOLDER = "application/vnd.google-apps.folder"

# Replaced by tests.
transport: httpx.BaseTransport | None = None


class DriveError(Exception):
    pass


def _client() -> httpx.Client:
    return httpx.Client(timeout=120, transport=transport)


def credentials() -> tuple[str, str]:
    return db.get_setting("google_client_id"), security.unseal(db.get_setting("google_client_secret"))


def consent_url(redirect_uri: str, state: str) -> str:
    client_id, _ = credentials()
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent select_account", "state": state,
    })


def _check(res: httpx.Response) -> httpx.Response:
    if res.status_code >= 400:
        try:
            error = res.json().get("error")
            detail = error.get("message") if isinstance(error, dict) else error
        except ValueError:
            detail = res.text[:200]
        raise DriveError(f"Google said: {detail} ({res.status_code})")
    return res


def connect_account(code: str, redirect_uri: str) -> str:
    client_id, client_secret = credentials()
    with _client() as http:
        tokens = _check(http.post(TOKEN_URL, data={
            "code": code, "client_id": client_id, "client_secret": client_secret,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code",
        })).json()
    if "refresh_token" not in tokens:
        raise DriveError("Google didn't grant ongoing access. Try connecting again.")
    # The id token came straight from Google over TLS, so reading it is enough.
    payload = tokens.get("id_token", "..").split(".")[1]
    email = "Google Drive"
    if payload:
        email = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("email", email)
    existing = db.one("SELECT id FROM drive_accounts WHERE email = ?", email)
    sealed = security.seal(tokens["refresh_token"])
    if existing:
        db.update("drive_accounts", existing["id"], refresh_token=sealed, error="")
    else:
        db.insert("drive_accounts", email=email, refresh_token=sealed, created_at=db.now())
    return email


class Drive:
    def __init__(self, account) -> None:
        self.id = account["id"]
        self.folders: dict[str, str] = json.loads(account["folders"])
        self.checked: set[str] = set()
        client_id, client_secret = credentials()
        self.http = _client()
        token = _check(self.http.post(TOKEN_URL, data={
            "client_id": client_id, "client_secret": client_secret, "grant_type": "refresh_token",
            "refresh_token": security.unseal(account["refresh_token"]),
        })).json()["access_token"]
        self.http.headers["Authorization"] = f"Bearer {token}"

    def close(self) -> None:
        self.http.close()

    def folder(self, path: str) -> str:
        """Id of a folder under DOCO/, creating whatever is missing."""
        full = "DOCO" + (f"/{path}" if path else "")
        parent, walked = "root", ""
        for part in full.split("/"):
            walked = f"{walked}/{part}" if walked else part
            if walked in self.folders and walked not in self.checked:
                self._drop_if_trashed(walked)
            if walked not in self.folders:
                res = _check(self.http.post(API, json={"name": part, "mimeType": FOLDER, "parents": [parent]}))
                self.folders[walked] = res.json()["id"]
                db.update("drive_accounts", self.id, folders=json.dumps(self.folders))
            self.checked.add(walked)
            parent = self.folders[walked]
        return parent

    def _drop_if_trashed(self, walked: str) -> None:
        """Drive happily accepts uploads into a trashed folder, so ask first."""
        res = self.http.get(f"{API}/{self.folders[walked]}", params={"fields": "trashed"})
        if res.status_code != 404 and not _check(res).json().get("trashed"):
            return
        self.folders = {k: v for k, v in self.folders.items() if k != walked and not k.startswith(walked + "/")}
        db.update("drive_accounts", self.id, folders=json.dumps(self.folders))
        # Whatever was copied in there needs copying again.
        inside = walked[len("DOCO/"):] + "/" if "/" in walked else ""
        db.execute("UPDATE copies SET signature = '' WHERE target = ? AND substr(path, 1, ?) = ?",
                   f"drive:{self.id}", len(inside), inside)

    def forget_folders(self) -> None:
        """Someone deleted a folder in Drive; rebuild as needed."""
        self.folders = {}
        db.update("drive_accounts", self.id, folders="{}")

    def upload(self, path: str, content: bytes, file_id: str = "") -> str:
        """Create or replace the file at path. Returns its Drive id."""
        folder, _, name = path.rpartition("/")
        parent = self.folder(folder)
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        headers = {"X-Upload-Content-Type": mime}
        if file_id:
            current = self.http.get(f"{API}/{file_id}", params={"fields": "parents,trashed"})
            if current.status_code == 404 or current.json().get("trashed"):
                file_id = ""
        if file_id:
            params = {"uploadType": "resumable"}
            old = current.json().get("parents", [])
            if parent not in old:
                params.update(addParents=parent, removeParents=",".join(old))
            start = self.http.patch(f"{UPLOAD}/{file_id}", params=params, json={"name": name}, headers=headers)
        else:
            start = self.http.post(UPLOAD, params={"uploadType": "resumable"},
                                   json={"name": name, "parents": [parent]}, headers=headers)
        if start.status_code == 404:
            self.forget_folders()
        _check(start)
        return _check(self.http.put(start.headers["location"], content=content)).json()["id"]
