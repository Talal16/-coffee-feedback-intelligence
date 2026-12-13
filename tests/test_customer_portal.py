from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from apps.api.main import app
from cfi.api.dependencies import TenantPrincipal, get_tenant_principal
from cfi.db.base import Base
from cfi.db.models import Feedback, PortalCustomer, WhatsAppContact
from cfi.db.session import get_db


def _jpeg_with_exif() -> bytes:
    image = Image.new("RGB", (64, 48), (200, 120, 40))
    exif = Image.Exif()
    exif[0x010F] = "SyntheticCam"  # Make
    out = BytesIO()
    image.save(out, format="JPEG", exif=exif.tobytes())
    return out.getvalue()


@pytest.fixture()
def env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    state = {"principal": TenantPrincipal("portal-a")}
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_tenant_principal] = lambda: state["principal"]

    def use(tenant: str) -> None:
        state["principal"] = TenantPrincipal(tenant)

    with TestClient(app) as client:
        qr = client.post("/api/v1/qr/targets", json={"label": "Counter"}).json()
        yield client, db, qr["token"], use
    app.dependency_overrides.clear()


def _send(client, token, **extra):
    res = client.post(f"/api/v1/public/qr/{token}/feedback", json={"rating": 2, "text": "Cold coffee", **extra})
    assert res.status_code == 201, res.text
    return res.json()


def test_anonymous_feedback_gets_a_followable_case(env):
    client, _, token, _ = env
    sent = _send(client, token)
    assert sent["case_id"] and sent["receipt"]
    hist = client.post(f"/api/v1/public/qr/{token}/history", json={"receipts": [sent["receipt"]]}).json()
    assert hist["customer"] is None
    assert [(c["id"], c["status"], c["rating"]) for c in hist["items"]] == [(sent["case_id"], "received", 2)]
    # Without a secret nothing is returned, and a wrong receipt reveals nothing.
    assert client.post(f"/api/v1/public/qr/{token}/history", json={}).json()["items"] == []
    assert client.post(f"/api/v1/public/qr/{token}/history", json={"receipts": ["nope"]}).json()["items"] == []


def test_identical_anonymous_feedback_is_not_collapsed(env):
    client, _, token, _ = env
    a, b = _send(client, token), _send(client, token)
    assert a["case_id"] != b["case_id"]


def test_registration_requires_consent_and_a_contact(env):
    client, _, token, _ = env
    url = f"/api/v1/public/qr/{token}/register"
    assert client.post(url, json={"name": "Mona", "phone": "01012345678"}).json()["detail"] == "consent_required"
    assert client.post(url, json={"name": "Mona", "consent_store": True}).json()["detail"] == "phone_or_email_required"
    assert client.post(url, json={"name": "Mona", "email": "bad", "consent_store": True}).status_code == 422


def test_registered_customer_sees_history_across_visits_and_gets_opt_in(env):
    client, db, token, _ = env
    reg = client.post(f"/api/v1/public/qr/{token}/register", json={
        "name": "Mona", "phone": "010 1234 5678", "consent_store": True, "consent_contact": True}).json()
    secret = reg["customer_token"]
    first = _send(client, token, customer_token=secret)
    second = _send(client, token, customer_token=secret)
    hist = client.post(f"/api/v1/public/qr/{token}/history", json={"customer_token": secret}).json()
    assert hist["customer"]["name"] == "Mona"
    assert {c["id"] for c in hist["items"]} == {first["case_id"], second["case_id"]}

    customer = db.query(PortalCustomer).one()
    assert customer.phone_e164 == "+201012345678" and customer.token_hash != secret
    contact = db.query(WhatsAppContact).one()
    assert (contact.kind, contact.opt_in_status, contact.opt_in_source) == (
        "customer", "opted_in", "customer_portal_consent")


def test_no_contact_consent_means_no_whatsapp_opt_in(env):
    client, db, token, _ = env
    client.post(f"/api/v1/public/qr/{token}/register", json={
        "name": "Ali", "phone": "+201011111111", "consent_store": True, "consent_contact": False})
    assert db.query(WhatsAppContact).count() == 0


def test_forget_erases_contact_details_and_withdraws_opt_in(env):
    client, db, token, _ = env
    secret = client.post(f"/api/v1/public/qr/{token}/register", json={
        "name": "Mona", "phone": "+201012345678", "consent_store": True, "consent_contact": True}
    ).json()["customer_token"]
    sent = _send(client, token, customer_token=secret)
    assert client.post(f"/api/v1/public/qr/{token}/forget", json={"customer_token": secret}).json()["forgotten"]
    assert db.query(PortalCustomer).count() == 0
    assert db.query(WhatsAppContact).one().opt_in_status == "opted_out"
    assert all(f.customer_ref is None for f in db.query(Feedback).all())
    # The anonymous receipt still works for that feedback.
    hist = client.post(f"/api/v1/public/qr/{token}/history", json={"receipts": [sent["receipt"]]}).json()
    assert len(hist["items"]) == 1


def test_photo_is_reencoded_without_exif_and_requires_the_receipt(env):
    client, db, token, _ = env
    sent = _send(client, token)
    url = f"/api/v1/public/qr/{token}/cases/{sent['case_id']}/photo"
    photo = {"file": ("p.jpg", _jpeg_with_exif(), "image/jpeg")}
    assert client.post(url, files=photo, data={"receipt": "wrong"}).status_code == 404
    assert client.post(url, files={"file": ("x.gif", b"GIF89a", "image/gif")},
                       data={"receipt": sent["receipt"]}).status_code in (415, 422)
    ok = client.post(url, files=photo, data={"receipt": sent["receipt"]})
    assert ok.status_code == 201
    stored = client.get(f"/api/v1/customer-care/cases/{sent['case_id']}/photos/{ok.json()['id']}")
    assert stored.headers["content-type"] == "image/jpeg"
    assert not Image.open(BytesIO(stored.content)).getexif()
    for _ in range(2):
        client.post(url, files=photo, data={"receipt": sent["receipt"]})
    assert client.post(url, files=photo, data={"receipt": sent["receipt"]}).status_code == 409


def test_owner_moves_status_and_customer_sees_it(env):
    client, _, token, use = env
    sent = _send(client, token)
    cases = client.get("/api/v1/customer-care/cases").json()["items"]
    assert cases[0]["id"] == sent["case_id"] and cases[0]["customer"] is None
    for status in ("in_progress", "resolved"):
        assert client.patch(f"/api/v1/customer-care/cases/{sent['case_id']}",
                            json={"status": status}).json()["status"] == status
        hist = client.post(f"/api/v1/public/qr/{token}/history", json={"receipts": [sent["receipt"]]}).json()
        assert hist["items"][0]["status"] == status
    assert client.patch(f"/api/v1/customer-care/cases/{sent['case_id']}", json={"status": "done"}).status_code == 422

    use("portal-b")  # another tenant sees and changes nothing
    assert client.get("/api/v1/customer-care/cases").json()["items"] == []
    assert client.patch(f"/api/v1/customer-care/cases/{sent['case_id']}",
                        json={"status": "received"}).status_code == 404


def test_customer_care_is_admin_only():
    from fastapi import HTTPException
    from starlette.requests import Request

    from cfi.api.dependencies import _authorize_request

    for method in ("GET", "PATCH"):
        scope = {"type": "http", "method": method, "path": "/api/v1/customer-care/cases", "headers": []}
        with pytest.raises(HTTPException):
            _authorize_request(TenantPrincipal("t", role="analyst"), Request(scope))
