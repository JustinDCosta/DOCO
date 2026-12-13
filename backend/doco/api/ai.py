"""Provider settings (admin) and asking questions (everyone)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import db, security
from ..ai import providers, service

router = APIRouter(prefix="/api")


class Provider(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    kind: str = Field(pattern="^(openai|anthropic|gemini)$")
    base_url: str = Field(pattern=r"^https?://", max_length=300)
    model: str = Field(min_length=1, max_length=100)
    api_key: str | None = Field(None, max_length=400)
    effort: str = Field("", pattern="^(|low|medium|high)$")
    enabled: bool = True
    is_default: bool = False


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    owner: int | None = None


def _public(row) -> dict:
    return {**{k: row[k] for k in ("id", "name", "kind", "base_url", "model", "effort")},
            "enabled": bool(row["enabled"]), "is_default": bool(row["is_default"]), "has_key": bool(row["api_key"])}


@router.get("/providers")
def list_providers(user=Depends(security.admin_user)):
    return {"kinds": providers.KINDS, "items": [_public(r) for r in db.query("SELECT * FROM providers ORDER BY id")]}


def _save(body: Provider, provider_id: int | None) -> dict:
    values = body.model_dump(exclude={"api_key"})
    values.update(enabled=int(body.enabled), is_default=int(body.is_default))
    with db.transaction():
        if body.is_default:
            db.execute("UPDATE providers SET is_default = 0")
        if provider_id is None:
            provider_id = db.insert("providers", **values, api_key=security.seal(body.api_key or ""))
        else:
            old = db.one("SELECT * FROM providers WHERE id = ?", provider_id)
            if not old:
                raise HTTPException(404, "No such provider.")
            if body.api_key is not None:
                values["api_key"] = security.seal(body.api_key)
            elif old["base_url"] != body.base_url:
                # Never send a saved key to a new address.
                values["api_key"] = ""
            db.update("providers", provider_id, **values)
    return _public(db.one("SELECT * FROM providers WHERE id = ?", provider_id))


@router.post("/providers", status_code=201)
def add_provider(body: Provider, user=Depends(security.admin_user)):
    return _save(body, None)


@router.put("/providers/{provider_id}")
def edit_provider(provider_id: int, body: Provider, user=Depends(security.admin_user)):
    return _save(body, provider_id)


@router.delete("/providers/{provider_id}")
def remove_provider(provider_id: int, user=Depends(security.admin_user)):
    db.execute("DELETE FROM providers WHERE id = ?", provider_id)
    return {"ok": True}


@router.post("/providers/{provider_id}/test")
def test_provider(provider_id: int, user=Depends(security.admin_user)):
    row = db.one("SELECT * FROM providers WHERE id = ?", provider_id)
    if not row:
        raise HTTPException(404, "No such provider.")
    try:
        reply = providers.complete(row, "Reply in three words or fewer.", "Say hello.")
    except providers.AIError as exc:
        raise HTTPException(502, str(exc))
    return {"reply": reply.strip()[:100]}


@router.get("/ask")
def ask_status(user=Depends(security.current_user)):
    provider = service.default_provider()
    return {"available": bool(provider) and bool(user["ai_enabled"]), "provider": provider["name"] if provider else None,
            "enabled_for_you": bool(user["ai_enabled"])}


@router.post("/ask")
def ask(body: Question, user=Depends(security.current_user)):
    if not user["ai_enabled"]:
        raise HTTPException(403, "AI is turned off for your account.")
    try:
        return service.ask(user, body.question, body.owner)
    except providers.AIError as exc:
        raise HTTPException(502, str(exc))
