"""Owner WhatsApp channel routes. Management endpoints need admin or owner; channel settings and
standing rules need the owner. The Meta webhook is public but every POST is HMAC-verified."""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from cfi.api.dependencies import ROLE_RANK, TenantPrincipal, get_tenant_principal
from cfi.core.config import get_settings
from cfi.db.models import WhatsAppContact, WhatsAppMessage, WhatsAppRule, WhatsAppTemplate
from cfi.db.session import get_db
from cfi.services import team_whatsapp as team_svc, whatsapp_graph, whatsapp_owner as svc
from cfi.services.audit import record_audit_event
from cfi.services.connectors.whatsapp_cloud import verify_signature

router = APIRouter(prefix="/whatsapp", tags=["whatsapp-owner"])


def _send_team_reply(db: Session, tenant_id: str, phone_number_id: str, sender: str, reply: str) -> None:
    """Send a fixed-text answer to a verified team member. Failures are audited, never raised to Meta."""
    import httpx
    try:
        whatsapp_graph.get_graph_client().send_text(phone_number_id, sender.lstrip("+"), reply)
        record_audit_event(db, tenant_id, "team_whatsapp.reply_sent", "whatsapp_channel", tenant_id, {})
    except (whatsapp_graph.GraphError, httpx.HTTPError):
        record_audit_event(db, tenant_id, "team_whatsapp.reply_failed", "whatsapp_channel", tenant_id, {})


def _admin(principal: TenantPrincipal) -> None:
    if ROLE_RANK.get(principal.role, -1) < ROLE_RANK["admin"]:
        raise HTTPException(status_code=403, detail="Admin role required")


def _owner(principal: TenantPrincipal) -> None:
    if principal.role != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")


def _contact_view(c: WhatsAppContact) -> dict:
    return {
        "id": c.id, "phone": c.phone_e164, "display_name": c.display_name, "kind": c.kind,
        "team_role": c.team_role, "opt_in_status": c.opt_in_status, "opt_in_source": c.opt_in_source,
        "opt_in_at": c.opt_in_at, "in_window": svc.in_window(c),
    }


def _message_view(m: WhatsAppMessage) -> dict:
    return {
        "id": m.id, "contact_id": m.contact_id, "direction": m.direction, "kind": m.kind,
        "body": m.body, "template_name": m.template_name, "status": m.status, "error": m.error,
        "created_at": m.created_at, "sent_at": m.sent_at,
    }


def _rule_view(r: WhatsAppRule) -> dict:
    return {
        "id": r.id, "contact_id": r.contact_id, "kind": r.kind, "template_name": r.template_name,
        "enabled": r.enabled, "enabled_by": r.enabled_by, "enabled_at": r.enabled_at,
    }


def _raise(error: svc.WhatsAppError):
    raise HTTPException(status_code=error.http_status, detail=error.code)


def _graph():
    try:
        return whatsapp_graph.get_graph_client()
    except whatsapp_graph.GraphError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/settings")
def get_settings_view(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    _admin(principal)
    s = get_settings()
    phone_id, waba_id = svc.get_channel_ids(db, principal.tenant_id)
    return {
        "token_configured": bool(s.whatsapp_access_token),
        "app_secret_configured": bool(s.whatsapp_app_secret),
        "verify_token_configured": bool(s.whatsapp_verify_token),
        "graph_version": s.whatsapp_graph_version,
        "assistant_name": s.assistant_name,
        "phone_number_id": phone_id,
        "waba_id": waba_id,
        "send_limit_per_hour": s.whatsapp_send_per_hour_limit,
    }


class ChannelIds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone_number_id: str = Field(min_length=6, max_length=20)
    waba_id: str = Field(min_length=6, max_length=20)


@router.put("/settings")
def put_settings(payload: ChannelIds, principal: TenantPrincipal = Depends(get_tenant_principal),
                 db: Session = Depends(get_db)):
    _owner(principal)
    try:
        svc.set_channel_ids(db, principal.tenant_id, payload.phone_number_id, payload.waba_id,
                            actor=principal.api_key_id or "owner")
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return {"saved": True}


class ContactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(min_length=8, max_length=24)
    display_name: str = Field(default="", max_length=120)
    kind: str = Field(min_length=4, max_length=10)
    team_role: str | None = Field(default=None, max_length=20)


@router.get("/contacts")
def list_contacts(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    _admin(principal)
    rows = db.query(WhatsAppContact).filter_by(tenant_id=principal.tenant_id).order_by(WhatsAppContact.created_at).all()
    return {"items": [_contact_view(r) for r in rows]}


@router.post("/contacts", status_code=201)
def create_contact(payload: ContactCreate, principal: TenantPrincipal = Depends(get_tenant_principal),
                   db: Session = Depends(get_db)):
    _admin(principal)
    try:
        row = svc.create_contact(db, principal.tenant_id, payload.phone, payload.display_name, payload.kind,
                                 payload.team_role, principal.role, principal.api_key_id or principal.role)
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return _contact_view(row)


class OptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(min_length=8, max_length=12)
    source: str = Field(min_length=3, max_length=120)


@router.put("/contacts/{contact_id}/opt-in")
def change_opt_in(contact_id: str, payload: OptIn, principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    _admin(principal)
    row = db.query(WhatsAppContact).filter_by(id=contact_id, tenant_id=principal.tenant_id).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    try:
        svc.set_opt_in(db, principal.tenant_id, row, payload.status, payload.source,
                       actor=principal.api_key_id or principal.role)
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return _contact_view(row)


@router.get("/templates")
def list_templates(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    _admin(principal)
    rows = db.query(WhatsAppTemplate).filter_by(tenant_id=principal.tenant_id).order_by(WhatsAppTemplate.name).all()
    return {"items": [{"name": r.name, "language": r.language, "category": r.category,
                       "status": r.status, "synced_at": r.synced_at} for r in rows]}


@router.post("/templates/sync")
def sync_templates(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    _admin(principal)
    client = _graph()
    try:
        count = svc.sync_templates(db, principal.tenant_id, client)
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return {"synced": count}


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contact_id: str = Field(min_length=36, max_length=36)
    text: str | None = Field(default=None, max_length=svc.MAX_TEXT + 1)
    template_name: str | None = Field(default=None, max_length=120)
    template_language: str = Field(default="en_US", max_length=20)
    idempotency_key: str = Field(min_length=8, max_length=120)


@router.post("/messages", status_code=201)
def request_message(payload: MessageCreate, principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    _admin(principal)
    contact = db.query(WhatsAppContact).filter_by(id=payload.contact_id, tenant_id=principal.tenant_id).one_or_none()
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    try:
        row = svc.request_message(db, principal.tenant_id, contact, text=payload.text,
                                  template_name=payload.template_name, template_language=payload.template_language,
                                  idempotency_key=payload.idempotency_key,
                                  actor=principal.api_key_id or principal.role)
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return _message_view(row)


@router.get("/messages")
def list_messages(limit: int = 50, principal: TenantPrincipal = Depends(get_tenant_principal),
                  db: Session = Depends(get_db)):
    _admin(principal)
    rows = (db.query(WhatsAppMessage).filter_by(tenant_id=principal.tenant_id)
            .order_by(WhatsAppMessage.created_at.desc()).limit(min(max(limit, 1), 200)).all())
    return {"items": [_message_view(r) for r in rows]}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool


@router.post("/messages/{message_id}/decision")
def decide(message_id: str, payload: Decision, principal: TenantPrincipal = Depends(get_tenant_principal),
           db: Session = Depends(get_db)):
    _admin(principal)
    row = db.query(WhatsAppMessage).filter_by(id=message_id, tenant_id=principal.tenant_id, direction="out").one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Message not found")
    actor = principal.api_key_id or principal.role
    try:
        svc.decide_message(db, principal.tenant_id, row, principal.role, actor, payload.approve)
        if payload.approve:
            svc.send_message(db, principal.tenant_id, row, _graph())
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return _message_view(row)


class RuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contact_id: str = Field(min_length=36, max_length=36)
    kind: str = Field(min_length=4, max_length=20)
    template_name: str = Field(min_length=1, max_length=120)


@router.get("/rules")
def list_rules(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    _admin(principal)
    rows = db.query(WhatsAppRule).filter_by(tenant_id=principal.tenant_id).all()
    return {"items": [_rule_view(r) for r in rows]}


@router.post("/rules", status_code=201)
def create_rule(payload: RuleCreate, principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    _owner(principal)
    contact = db.query(WhatsAppContact).filter_by(id=payload.contact_id, tenant_id=principal.tenant_id).one_or_none()
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    try:
        row = svc.create_rule(db, principal.tenant_id, contact, payload.kind, payload.template_name,
                              principal.role, principal.api_key_id or "owner")
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return _rule_view(row)


@router.post("/rules/{rule_id}/enable")
def enable_rule(rule_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
                db: Session = Depends(get_db)):
    _owner(principal)
    rule = db.query(WhatsAppRule).filter_by(id=rule_id, tenant_id=principal.tenant_id).one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    contact = db.get(WhatsAppContact, rule.contact_id)
    try:
        svc.enable_rule(db, principal.tenant_id, rule, contact, principal.role, principal.api_key_id or "owner")
    except svc.WhatsAppError as error:
        db.rollback()
        _raise(error)
    db.commit()
    return _rule_view(rule)


@router.post("/rules/run")
def run_rules(principal: TenantPrincipal = Depends(get_tenant_principal), db: Session = Depends(get_db)):
    _admin(principal)
    client = _graph()
    summary = svc.run_enabled_rules(db, principal.tenant_id, client, datetime.now(timezone.utc))
    db.commit()
    return summary


# --- Meta webhook (public URL, HMAC-verified POSTs) -------------------------------------

@router.get("/webhook")
def verify_webhook(request: Request):
    settings = get_settings()
    params = request.query_params
    if not settings.whatsapp_verify_token or params.get("hub.mode") != "subscribe" \
            or params.get("hub.verify_token") != settings.whatsapp_verify_token:
        raise HTTPException(status_code=403, detail="Verification failed")
    return Response(content=params.get("hub.challenge", ""), media_type="text/plain")


@router.post("/webhook")
async def receive_webhook(request: Request, x_hub_signature_256: str | None = Header(default=None),
                          db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.whatsapp_app_secret:
        raise HTTPException(status_code=503, detail="Webhook secret not configured")
    raw = await request.body()
    if not verify_signature(settings.whatsapp_app_secret, raw, x_hub_signature_256):
        raise HTTPException(status_code=403, detail="Invalid signature")
    try:
        payload = json.loads(raw or b"{}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON") from exc
    now = datetime.now(timezone.utc)
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            phone_number_id = (value.get("metadata") or {}).get("phone_number_id")
            tenant_id = svc.tenant_for_phone_number_id(db, str(phone_number_id or ""))
            if tenant_id is None:
                continue  # unknown number: acknowledge and ignore
            for status in value.get("statuses") or []:
                if isinstance(status.get("id"), str) and isinstance(status.get("status"), str):
                    svc.handle_status_update(db, tenant_id, status["id"], status["status"])
            for message in value.get("messages") or []:
                if message.get("type") != "text":
                    continue
                body = (message.get("text") or {}).get("body")
                if isinstance(message.get("id"), str) and isinstance(body, str):
                    sender = str(message.get("from") or "")
                    team = team_svc.team_contact_for(db, tenant_id, sender)
                    if team is not None:
                        # Keep a stored row like any inbound, but never store a code-shaped text from an
                        # unverified member. A duplicate Meta retry returns None and skips the team logic.
                        stored_text = body
                        if team.verified_at is None and team_svc.looks_like_code(body):
                            stored_text = "[verification attempt]"
                        row = svc.handle_inbound(db, tenant_id, sender, stored_text, message["id"], now)
                        if row is not None:
                            reply = team_svc.handle_team_message(db, tenant_id, team, body, now)
                            if reply:
                                _send_team_reply(db, tenant_id, str(phone_number_id or ""), sender, reply)
                    else:
                        svc.handle_inbound(db, tenant_id, sender, body, message["id"], now)
    db.commit()
    return {"received": True}


# --- Team security (owner issues codes; admins can stop a member) -----------------------

def _team_contact(db: Session, tenant_id: str, contact_id: str) -> WhatsAppContact:
    contact = db.query(WhatsAppContact).filter_by(id=contact_id, tenant_id=tenant_id, kind="team").one_or_none()
    if contact is None:
        raise HTTPException(status_code=404, detail="Team member not found")
    return contact


@router.post("/team/{contact_id}/verification-code")
def issue_team_code(contact_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
                    db: Session = Depends(get_db)):
    if principal.role != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")
    contact = _team_contact(db, principal.tenant_id, contact_id)
    code = team_svc.issue_code(db, principal.tenant_id, contact, actor=principal.role)
    db.commit()
    # Shown once to the owner, who passes it to the team member. Never stored in plain text.
    return {"code": code, "expires_in_minutes": int(team_svc.CODE_TTL.total_seconds() // 60)}


@router.post("/team/{contact_id}/stop")
def stop_team_member(contact_id: str, principal: TenantPrincipal = Depends(get_tenant_principal),
                     db: Session = Depends(get_db)):
    if ROLE_RANK.get(principal.role, -1) < ROLE_RANK["admin"]:
        raise HTTPException(status_code=403, detail="Admin role required")
    contact = _team_contact(db, principal.tenant_id, contact_id)
    team_svc.stop_member(db, principal.tenant_id, contact, actor=principal.role)
    db.commit()
    return {"id": contact.id, "team_active": False}


# --- Team write requests (listed by admins, decided only by the owner; approval runs one whitelisted action) ---

class TeamRequestDecision(BaseModel):
    approve: bool


def _request_view(row) -> dict:
    from cfi.services import secretary
    return {"id": row.id, "contact_id": row.contact_id, "body": row.body, "status": row.status,
            "action": row.action, "action_args": row.action_args, "action_label": secretary.describe(row),
            "result": row.result, "executed_at": row.executed_at.isoformat() if row.executed_at else None,
            "decided_by": row.decided_by, "created_at": row.created_at.isoformat() if row.created_at else None}


@router.get("/team-requests")
def list_team_requests(principal: TenantPrincipal = Depends(get_tenant_principal),
                       db: Session = Depends(get_db)):
    from cfi.db.models import WhatsAppTeamRequest
    if ROLE_RANK.get(principal.role, -1) < ROLE_RANK["admin"]:
        raise HTTPException(status_code=403, detail="Admin role required")
    rows = (db.query(WhatsAppTeamRequest).filter_by(tenant_id=principal.tenant_id)
            .order_by(WhatsAppTeamRequest.created_at.desc()).limit(100).all())
    return {"items": [_request_view(r) for r in rows]}


@router.post("/team-requests/{request_id}/decision")
def decide_team_request(request_id: str, payload: TeamRequestDecision,
                        principal: TenantPrincipal = Depends(get_tenant_principal),
                        db: Session = Depends(get_db)):
    try:
        row = team_svc.decide_write_request(db, principal.tenant_id, request_id, payload.approve,
                                            actor_role=principal.role, actor=principal.role)
        if payload.approve:
            from cfi.services import secretary
            secretary.execute(db, row, principal.api_key_id or principal.role)
    except team_svc.RequestError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.http_status, detail=exc.code) from exc
    db.commit()
    return _request_view(row)
