"""Exercise the built staff PWA on localhost against an isolated SQLite CFI test session.
Serve apps/staff-pwa/dist on 127.0.0.1:4321. Authentication is explicitly substituted.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from test_action_tasks import (_setup, _close, app, TestClient, TenantPrincipal, get_tenant_principal)
from playwright.sync_api import sync_playwright

db, engine, issue = _setup("owner")
client=TestClient(app)
try:
    tasks=client.post(f"/api/v1/issues/{issue}/tasks",json={"branch_ids":["br-1","br-2"],"roles":["staff"]}).json()["tasks"]
    assert len(tasks)==2
    app.dependency_overrides[get_tenant_principal]=lambda: TenantPrincipal("owner-a",role="analyst")
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path="/usr/bin/chromium")
        p=b.new_page(viewport={"width":375,"height":850},service_workers="block")
        def route(r):
            req=r.request
            res=client.request(req.method,req.url.split('4321')[-1],content=req.post_data,headers={'Content-Type':'application/json'})
            r.fulfill(status=res.status_code,content_type="application/json",body=res.content)
        p.route("**/api/v1/**",route)
        p.goto('http://127.0.0.1:4321/')
        p.locator("input").fill("SYNTHETIC")
        p.locator(".card button").click()
        p.locator("article").first.wait_for()
        assert p.locator("article").count()==2
        p.locator("select").select_option("br-1")
        assert p.locator("article").count()==1
        p.locator("article input").fill("Synthetic progress")
        p.locator("article button").click()
        p.locator('article[data-state=done]').wait_for()
        p.locator("header button").first.click()
        assert "Done" in p.locator("article").inner_text()
        assert p.evaluate('document.documentElement.scrollWidth')==375
        assert 'SYNTHETIC' not in p.evaluate('JSON.stringify([localStorage,sessionStorage])')
        task_id=next(t['id'] for t in tasks if t['branch_id']=='br-1')
        app.dependency_overrides[get_tenant_principal]=lambda: TenantPrincipal("owner-a",role="admin")
        assert client.post(f"/api/v1/action-tasks/{task_id}/verify").status_code==200
        p.locator(".overview .ghost").click()
        p.locator("article[data-state=verified]").wait_for()
        app.dependency_overrides[get_tenant_principal]=lambda: TenantPrincipal("owner-b",role="owner")
        assert client.get("/api/v1/action-tasks").json()==[]
        p.locator("header button").last.click()
        assert not p.locator("article").count()
        page=b.new_page()
        page.goto("http://127.0.0.1:4321/")
        page.evaluate("navigator.serviceWorker.ready.then(r=>r.scope)")
        assert page.evaluate("document.querySelector('link[rel=manifest]').href").endswith("manifest.webmanifest")
        b.close()
        print("PASS staff UI, assignment, completion, admin verification, second tenant isolation, service worker")
finally:
    _close(db,engine)
