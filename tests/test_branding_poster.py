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
from cfi.db.session import get_db
from cfi.services.branding import BrandingError, sanitize_svg


def _png(w=40, h=20) -> bytes:
    out = BytesIO()
    Image.new("RGBA", (w, h), (15, 94, 90, 255)).save(out, format="PNG")
    return out.getvalue()


@pytest.fixture()
def client_for():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    state = {"principal": TenantPrincipal("brand-a")}
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_tenant_principal] = lambda: state["principal"]

    def use(tenant: str, role: str = "owner") -> None:
        state["principal"] = TenantPrincipal(tenant, role=role)

    with TestClient(app) as client:
        yield client, use
    app.dependency_overrides.clear()


def test_svg_sanitiser_drops_scripts_handlers_and_external_refs():
    evil = b"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
      viewBox="0 0 10 10" onload="alert(1)">
      <script>alert(1)</script>
      <foreignObject><body xmlns="http://www.w3.org/1999/xhtml"><img src="x" onerror="alert(1)"/></body></foreignObject>
      <rect width="10" height="10" fill="url(http://evil.test/x)" onclick="steal()"/>
      <use xlink:href="http://evil.test/sprite.svg#a"/>
      <a href="javascript:alert(1)"><circle r="2"/></a>
      <circle cx="5" cy="5" r="3" fill="#0F5E5A" style="fill:url(#g)"/>
    </svg>"""
    clean = sanitize_svg(evil).decode()
    for bad in ("script", "onload", "onclick", "onerror", "foreignObject", "evil.test", "javascript"):
        assert bad not in clean
    assert "viewBox" in clean and 'fill="#0F5E5A"' in clean and "url(#g)" in clean


def test_svg_with_entities_or_wrong_root_is_refused():
    with pytest.raises(BrandingError):
        sanitize_svg(b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
                     b'<svg xmlns="http://www.w3.org/2000/svg">&x;</svg>')
    with pytest.raises(BrandingError):
        sanitize_svg(b"<html><body/></html>")


def test_logo_upload_validation_and_tenant_scope(client_for):
    client, use = client_for
    assert client.get("/api/v1/branding").json()["has_logo"] is False
    bad = client.put("/api/v1/branding/logo", files={"file": ("x.gif", b"GIF89a....", "image/gif")})
    assert bad.status_code == 415
    big = client.put("/api/v1/branding/logo", files={"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"0" * 600_000,
                                                              "image/png")})
    assert big.status_code == 413
    fake = client.put("/api/v1/branding/logo", files={"file": ("x.png", b"\x89PNG\r\n\x1a\nnope", "image/png")})
    assert fake.status_code == 422

    ok = client.put("/api/v1/branding/logo", files={"file": ("logo.png", _png(), "image/png")})
    assert ok.status_code == 200 and ok.json()["has_logo"] and ok.json()["poster_ready"]
    assert client.get("/api/v1/branding/logo").headers["content-type"] == "image/png"

    use("brand-b")
    assert client.get("/api/v1/branding").json()["has_logo"] is False
    assert client.get("/api/v1/branding/logo").status_code == 404


def test_svg_logo_is_sanitised_and_served_with_csp(client_for):
    client, _ = client_for
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 4"><script>x()</script><rect width="4" height="4"/></svg>'
    res = client.put("/api/v1/branding/logo", files={"file": ("logo.svg", svg, "image/svg+xml"),
                                                    "raster": ("logo.png", _png(), "image/png")})
    assert res.status_code == 200 and res.json()["content_type"] == "image/svg+xml"
    served = client.get("/api/v1/branding/logo")
    assert b"script" not in served.content
    assert "default-src 'none'" in served.headers["content-security-policy"]
    assert served.headers["x-content-type-options"] == "nosniff"


def test_viewer_cannot_change_logo():
    from fastapi import HTTPException
    from starlette.requests import Request

    from cfi.api.dependencies import _authorize_request

    scope = {"type": "http", "method": "PUT", "path": "/api/v1/branding/logo", "headers": []}
    with pytest.raises(HTTPException) as exc:
        _authorize_request(TenantPrincipal("t", role="analyst"), Request(scope))
    assert exc.value.status_code == 403


@pytest.mark.parametrize("fmt,size,magic", [("pdf", "a4", b"%PDF"), ("pdf", "a5", b"%PDF"),
                                            ("png", "share", b"\x89PNG")])
def test_poster_formats(client_for, fmt, size, magic):
    client, use = client_for
    client.put("/api/v1/branding/logo", files={"file": ("logo.png", _png(), "image/png")})
    target = client.post("/api/v1/qr/targets", json={"label": "Main door"}).json()
    res = client.get(f"/api/v1/qr/targets/{target['id']}/poster", params={"format": fmt, "size": size})
    assert res.status_code == 200 and res.content.startswith(magic)
    assert "attachment" in res.headers["content-disposition"]
    if fmt == "png":
        assert Image.open(BytesIO(res.content)).size == (1080, 1528)

    listed = client.get("/api/v1/qr/targets").json()["items"]
    assert [t["id"] for t in listed] == [target["id"]]
    use("brand-b")
    assert client.get(f"/api/v1/qr/targets/{target['id']}/poster").status_code == 404
    assert client.get("/api/v1/qr/targets").json()["items"] == []


def test_public_branding_by_qr_token(client_for):
    client, _ = client_for
    target = client.post("/api/v1/qr/targets", json={"label": "Main door"}).json()
    assert client.get(f"/api/v1/public/qr/{target['token']}/branding").json()["has_logo"] is False
    assert client.get(f"/api/v1/public/qr/{target['token']}/logo").status_code == 404
    client.put("/api/v1/branding/logo", files={"file": ("logo.png", _png(), "image/png")})
    assert client.get(f"/api/v1/public/qr/{target['token']}/branding").json()["has_logo"] is True
    assert client.get(f"/api/v1/public/qr/{target['token']}/logo").content.startswith(b"\x89PNG")
    assert client.get("/api/v1/public/qr/not-a-token/branding").status_code == 404
