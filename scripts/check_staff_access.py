"""Built dashboard and PWA against isolated SQLite via FastAPI TestClient, real bearer auth."""

from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit
from unittest.mock import patch

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tests"))
from test_action_tasks import _setup, _close, app, TestClient, get_tenant_principal  # noqa: E402
from cfi.core.config import Settings  # noqa: E402

db, engine, issue = _setup()
app.dependency_overrides.pop(get_tenant_principal)
owner_token = secrets.token_hex(32)
settings = Settings(
    app_env="production",
    cfi_tenant_api_keys=f"owner-a={owner_token}",
    cfi_rate_limit_secret=secrets.token_hex(32),
)
client = TestClient(app)
owner = {"Authorization": f"Bearer {owner_token}"}


def route(r):
    req = r.request
    url = urlsplit(req.url)
    if url.path.startswith("/api/v1/"):
        headers = {
            "Content-Type": "application/json",
            "Authorization": req.headers.get("authorization", ""),
        }
        res = client.request(
            req.method, url.path + "?" + url.query, content=req.post_data, headers=headers
        )
        r.fulfill(status=res.status_code, content_type="application/json", body=res.content)
    elif url.hostname == "localhost" and url.port in (4321, 4322):
        folder = "dashboard" if url.port == 4322 else "staff-pwa"
        file = root / "apps" / folder / "dist" / (url.path.strip("/") or "index.html")
        if file.is_file() and file.resolve().is_relative_to(root / "apps" / folder / "dist"):
            r.fulfill(path=file)
        else:
            r.fulfill(status=404)
    else:
        r.abort()


try:
    with patch("cfi.api.dependencies.get_settings", return_value=settings), sync_playwright() as pw:
        rows = client.post(
            f"/api/v1/issues/{issue}/tasks",
            headers=owner,
            json={"branch_ids": ["br-1", "br-2"], "roles": ["staff", "branch_manager"]},
        ).json()["tasks"]
        b = pw.chromium.launch(executable_path="/usr/bin/chromium")

        def page(port, width):
            p = b.new_page(viewport={"width": width, "height": 850}, service_workers="block")
            p.set_default_timeout(4500)
            p.route("**/*", route)
            p.goto(f"http://localhost:{port}/")
            return p

        d = page(4322, 1440)
        d.locator(".key-form input").fill(owner_token)
        d.locator(".key-form button").click()
        d.locator(".key-form").wait_for(state="hidden")
        if d.locator(".shell").get_attribute("dir") == "rtl":
            d.locator(".lang-switch").first.click()
        d.locator(".workspace-menu summary").click()
        d.get_by_text("Owner setup", exact=True).first.click()
        panel = d.locator(".staff-access")
        panel.locator("input").fill("Shift A")
        panel.locator("select").first.select_option("br-1")
        panel.locator("form button").click()
        secret = panel.locator("code").inner_text()
        panel.locator("aside button").click()
        assert secret not in d.evaluate("JSON.stringify([localStorage,sessionStorage])")
        d.locator(".lang-switch").first.click()
        assert "وصول الموظفين" in panel.inner_text()
        p = page(4321, 375)
        p.locator("input").fill(secret)
        p.locator(".card button").click()
        p.locator("article").wait_for()
        assert p.locator("article").count() == 1 and len(rows) == 4
        p.locator("article button").click()
        p.locator("article[data-state=done]").wait_for()
        task = next(t for t in rows if t["branch_id"] == "br-1" and t["assigned_role"] == "staff")
        assert (
            client.post("/api/v1/action-tasks/" + task["id"] + "/verify", headers=owner).status_code
            == 200
        )
        p.locator(".overview .ghost").click()
        p.locator("article[data-state=verified]").wait_for()
        d.on("dialog", lambda dialog: dialog.accept())
        panel.locator("div button").click()
        panel.locator("div button").wait_for(state="hidden")
        p.locator(".overview .ghost").click()
        p.locator(".card input").wait_for()
        assert not p.locator("article").count()
        b.close()
        print(
            "PASS staff access issuance, branch scope, task completion, verification and revocation"
        )
finally:
    _close(db, engine)
