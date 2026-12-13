"""Where the copies are and whether they're healthy. Admin only."""
import secrets
import shutil

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from .. import db, security, worker
from ..backup import disk, drive, sync
from ..config import config

router = APIRouter(prefix="/api")


class GoogleApp(BaseModel):
    client_id: str = Field(min_length=10, max_length=200)
    client_secret: str = Field(min_length=6, max_length=200)


def redirect_uri(request: Request) -> str:
    if config.public_url:
        return f"{config.public_url}/api/drive/callback"
    return str(request.url_for("drive_callback"))


def _summary(target: str, total: int) -> dict:
    row = db.one(
        "SELECT sum(error = '') AS ok, sum(error != '') AS failed, max(updated_at) AS last "
        "FROM copies WHERE target = ?", target)
    error = db.one("SELECT error FROM copies WHERE target = ? AND error != '' LIMIT 1", target)
    waiting = len(sync.pending(target))
    return {
        "copied": max(total - waiting - (row["failed"] or 0), 0), "total": total,
        "failed": row["failed"] or 0, "last": row["last"], "error": error["error"] if error else "",
    }


@router.get("/storage")
def storage(request: Request, user=Depends(security.admin_user)):
    total = db.one("SELECT count(*) AS n FROM documents WHERE status IN ('ready','failed')")["n"]
    usage = shutil.disk_usage(config.data_dir)
    places = [{"id": "primary", "kind": "disk", "name": "Main library", "available": True,
               "copied": total, "total": total, "failed": 0, "free": usage.free, "size": usage.total}]
    for name, root in config.mirrors.items():
        ok = disk.available(root)
        place = {"id": f"disk:{name}", "kind": "disk", "name": name, "available": ok,
                 **_summary(f"disk:{name}", total)}
        if ok:
            usage = shutil.disk_usage(root)
            place.update(free=usage.free, size=usage.total)
        places.append(place)
    for account in db.query("SELECT * FROM drive_accounts"):
        target = f"drive:{account['id']}"
        summary = _summary(target, total)
        summary["error"] = account["error"] or summary["error"]
        places.append({"id": target, "kind": "drive", "name": account["email"],
                       "available": not account["error"], **summary})
    client_id = db.get_setting("google_client_id")
    return {
        "places": places,
        "google": {"configured": bool(client_id), "client_id": client_id, "redirect_uri": redirect_uri(request)},
        "last_verify": float(db.get_setting("last_verify", "0")) or None,
        "repaired": int(db.get_setting("last_verify_repaired", "0")),
    }


@router.post("/storage/verify")
def verify(user=Depends(security.admin_user)):
    repaired = sync.verify()
    worker.wake()
    return {"repaired": repaired}


@router.post("/storage/retry")
def retry(user=Depends(security.admin_user)):
    db.execute("UPDATE copies SET updated_at = 0 WHERE error != ''")
    worker.wake()
    return {"ok": True}


@router.put("/drive/app")
def set_google_app(body: GoogleApp, user=Depends(security.admin_user)):
    db.set_setting("google_client_id", body.client_id.strip())
    db.set_setting("google_client_secret", security.seal(body.client_secret.strip()))
    return {"ok": True}


@router.get("/drive/start")
def start(request: Request, user=Depends(security.admin_user)):
    if not db.get_setting("google_client_id"):
        raise HTTPException(400, "Add your Google client ID first.")
    state = secrets.token_urlsafe(24)
    db.set_setting("google_state", state)
    return {"url": drive.consent_url(redirect_uri(request), state)}


@router.get("/drive/callback", name="drive_callback")
def callback(request: Request, state: str = "", code: str = "", user=Depends(security.admin_user)):
    expected = db.get_setting("google_state")
    db.set_setting("google_state", "")
    if not expected or not secrets.compare_digest(state.encode(), expected.encode()) or not code:
        return RedirectResponse("/settings/backup?drive=cancelled")
    try:
        drive.connect_account(code, redirect_uri(request))
    except Exception:
        return RedirectResponse("/settings/backup?drive=failed")
    worker.wake()
    return RedirectResponse("/settings/backup?drive=connected")


@router.delete("/drive/{account_id}")
def disconnect(account_id: int, user=Depends(security.admin_user)):
    db.execute("DELETE FROM drive_accounts WHERE id = ?", account_id)
    db.execute("DELETE FROM copies WHERE target = ?", f"drive:{account_id}")
    return {"ok": True}
