from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Issue, TenantSetting, WhatsAppContact, WhatsAppMessage, WhatsAppTemplate
from cfi.db.session import get_db
from cfi.services.customer_thread import FIXED_MESSAGE


@pytest.fixture()
def env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    state = {"principal": TenantPrincipal("thread-a")}
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_tenant_principal] = lambda: state["principal"]

    def use(tenant: str, role: str = "owner") -> None:
        state["principal"] = TenantPrincipal(tenant, role=role)

    with TestClient(app) as client:
        token = client.post("/api/v1/qr/targets", json={"label": "Counter"}).json()["token"]
        yield client, db, token, use
    app.dependency_overrides.clear()


def _register(client, token, contact=True):
    return client.post(f"/api/v1/public/qr/{token}/register", json={
        "name": "Mona", "phone": "+201012345678", "consent_store": True, "consent_contact": contact,
    }).json()["customer_token"]


def _complaint(client, token, customer_token=None):
    return client.post(f"/api/v1/public/qr/{token}/feedback",
                       json={"rating": 1, "text": "Cold coffee", "customer_token": customer_token}).json()


def _history(client, token, **auth):
    return client.post(f"/api/v1/public/qr/{token}/history", json=auth).json()["items"]


def test_reply_shows_in_app_and_waits_for_whatsapp_approval_inside_window(env):
    client, db, token, _ = env
    secret = _register(client, token)
    case = _complaint(client, token, secret)
    contact = db.query(WhatsAppContact).one()
    contact.last_inbound_at = datetime.now(timezone.utc) - timedelta(hours=1)  # inside the 24h window
    db.commit()

    reply = client.post(f"/api/v1/customer-care/cases/{case['case_id']}/messages", json={"body": "Sorry! We fixed the machine."})
    assert reply.status_code == 201 and reply.json()["whatsapp"] == "pending_approval"
    wa = db.query(WhatsAppMessage).one()
    assert (wa.status, wa.body, wa.contact_id) == ("pending_approval", "Sorry! We fixed the machine.", contact.id)

    items = _history(client, token, customer_token=secret)
    assert items[0]["status"] == "in_progress"  # a reply moves a new case to "working on it"
    assert [(m["author"], m["body"]) for m in items[0]["messages"]] == [("staff", "Sorry! We fixed the machine.")]
    assert "whatsapp" not in items[0]["messages"][0]  # delivery details stay on the owner side


def test_reply_outside_window_or_without_consent_is_not_sent(env):
    client, db, token, _ = env
    anon = _complaint(client, token)
    r = client.post(f"/api/v1/customer-care/cases/{anon['case_id']}/messages", json={"body": "Thanks"}).json()
    assert r["whatsapp"] == "not_sent:anonymous"

    secret = _register(client, token)  # opted in, but never wrote to us: window closed
    case = _complaint(client, token, secret)
    r = client.post(f"/api/v1/customer-care/cases/{case['case_id']}/messages", json={"body": "Thanks"}).json()
    assert r["whatsapp"] == "not_sent:window_closed_use_template"
    assert db.query(WhatsAppMessage).count() == 0


def test_outside_window_uses_the_owner_configured_approved_template(env):
    client, db, token, _ = env
    secret = _register(client, token)
    case = _complaint(client, token, secret)
    db.add(WhatsAppTemplate(id="t1", tenant_id="thread-a", name="case_update", language="ar",
                            category="utility", status="APPROVED"))
    db.add(TenantSetting(id="s1", tenant_id="thread-a", key="whatsapp_case_template", value="case_update:ar"))
    db.commit()
    r = client.post(f"/api/v1/customer-care/cases/{case['case_id']}/messages", json={"body": "Thanks"}).json()
    assert r["whatsapp"] == "pending_approval"
    assert db.query(WhatsAppMessage).one().template_name == "case_update"


def test_no_contact_consent_never_reaches_whatsapp(env):
    client, db, token, _ = env
    secret = _register(client, token, contact=False)
    case = _complaint(client, token, secret)
    r = client.post(f"/api/v1/customer-care/cases/{case['case_id']}/messages", json={"body": "Hi"}).json()
    assert r["whatsapp"] == "not_sent:no_whatsapp_consent"


def test_customer_can_answer_in_the_thread_with_its_receipt_only(env):
    client, _, token, _ = env
    case = _complaint(client, token)
    url = f"/api/v1/public/qr/{token}/cases/{case['case_id']}/messages"
    assert client.post(url, json={"body": "Still cold", "receipt": "wrong"}).status_code == 404
    assert client.post(url, json={"body": "Still cold", "receipt": case["receipt"]}).status_code == 201
    owner = client.get("/api/v1/customer-care/cases").json()["items"][0]
    assert [(m["author"], m["body"]) for m in owner["messages"]] == [("customer", "Still cold")]


def test_improvement_done_closes_the_loop_once(env):
    client, db, token, _ = env
    secret = _register(client, token)
    case = _complaint(client, token, secret)
    db.query(WhatsAppContact).one().last_inbound_at = datetime.now(timezone.utc)
    db.commit()

    made = client.post(f"/api/v1/customer-care/cases/{case['case_id']}/improvement",
                       json={"title": "Fix the espresso machine temperature"})
    assert made.status_code == 201 and made.json()["approval_status"] == "proposed"
    issue_id = made.json()["issue_id"]

    # Not approved yet: resolving it must not tell the customer anything.
    client.patch(f"/api/v1/issues/{issue_id}", json={"status": "resolved"})
    assert _history(client, token, customer_token=secret)[0]["messages"] == []

    client.patch(f"/api/v1/issues/{issue_id}", json={"status": "in_progress"})
    db.get(Issue, issue_id).approval_status = "approved"
    db.commit()
    assert client.patch(f"/api/v1/issues/{issue_id}", json={"status": "resolved"}).status_code == 200
    item = _history(client, token, customer_token=secret)[0]
    assert item["status"] == "resolved"
    assert [(m["author"], m["body"]) for m in item["messages"]] == [("rafiq", FIXED_MESSAGE)]
    wa = db.query(WhatsAppMessage).one()
    assert (wa.status, wa.body) == ("pending_approval", FIXED_MESSAGE)

    # Closing it again sends nothing new.
    client.patch(f"/api/v1/issues/{issue_id}", json={"status": "closed"})
    assert len(_history(client, token, customer_token=secret)[0]["messages"]) == 1
    assert db.query(WhatsAppMessage).count() == 1


def test_issue_from_another_tenant_cannot_touch_cases(env):
    client, db, token, use = env
    case = _complaint(client, token)
    feedback_id = client.get("/api/v1/customer-care/cases").json()["items"][0]["feedback_id"]
    use("thread-b")
    other = Issue(id="other", tenant_id="thread-b", title="Other", evidence_ids=[feedback_id],
                  approval_status="approved", status="open")
    db.add(other)
    db.commit()
    client.patch("/api/v1/issues/other", json={"status": "resolved"})
    use("thread-a")
    assert _history(client, token, receipts=[case["receipt"]])[0]["messages"] == []


def test_reply_validation_and_tenant_scope(env):
    client, _, token, use = env
    case = _complaint(client, token)
    url = f"/api/v1/customer-care/cases/{case['case_id']}/messages"
    assert client.post(url, json={"body": ""}).status_code == 422
    use("thread-b")
    assert client.post(url, json={"body": "Hi"}).status_code == 404
