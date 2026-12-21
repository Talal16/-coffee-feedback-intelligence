from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from cfi.api.routes.assistant import router as assistant_router
from cfi.api.routes.ai_provider import router as ai_provider_router
from cfi.api.routes.api_keys import router as api_keys_router
from cfi.api.routes.auth import router as auth_router
from cfi.api.routes.whatsapp_owner import router as whatsapp_owner_router
from cfi.api.routes.audit import router as audit_router
from cfi.api.routes.catalog import router as catalog_router
from cfi.api.routes.competitors import router as competitors_router
from cfi.api.routes.connectors import router as connectors_router
from cfi.api.routes.growth import router as growth_router
from cfi.api.routes.growth_intelligence import router as growth_intelligence_router
from cfi.api.routes.owner_controls import features_router, monitoring_router, setup_router
from cfi.api.routes.feedback import router as feedback_router
from cfi.api.routes.health import router as health_router
from cfi.api.routes.governance import router as governance_router
from cfi.api.routes.imports import router as imports_router
from cfi.api.routes.jobs import router as jobs_router
from cfi.api.routes.operations import router as operations_router
from cfi.api.routes.outbound_webhooks import router as outbound_webhooks_router
from cfi.api.routes.orders import router as orders_router
from cfi.api.routes.analyst import router as analyst_router
from cfi.api.routes.action_tasks import router as action_tasks_router
from cfi.api.routes.dashboard import router as dashboard_router
from cfi.api.routes.discovery import router as discovery_router
from cfi.api.routes.actions import router as actions_router
from cfi.api.routes.privacy import router as privacy_router
from cfi.api.routes.rafiq import router as rafiq_router
from cfi.api.routes.webhooks import router as webhooks_router
from cfi.api.routes.qr import router as qr_router
from cfi.api.routes.branding import router as branding_router
from cfi.api.routes.customer_portal import owner_router as customer_care_router
from cfi.api.routes.customer_portal import public_router as customer_portal_router
from cfi.core.bootstrap import create_schema
from cfi.core.config import get_settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # SQLite/dev convenience only. Production startup never mutates the schema.
    if get_settings().app_env == "development":
        create_schema()
    yield


from cfi.core import log_redaction  # noqa: E402

log_redaction.install()

app = FastAPI(
    title="Coffee Feedback Intelligence API",
    version="0.4.0",
    description="Feedback → Intelligence → Action → Improvement",
    lifespan=lifespan,
)


@app.middleware("http")
async def disable_api_response_caching(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/v1/"):
        # API responses can contain tenant-scoped or anonymous customer data.
        # Prevent browser, proxy, and intermediary caches from reusing them.
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in get_settings().cfi_cors_origins.split(",") if origin.strip()],
    allow_credentials=True,  # origins are an explicit list; cookie sign-in needs credentials
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(audit_router, prefix="/api/v1")
app.include_router(api_keys_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(whatsapp_owner_router, prefix="/api/v1")
app.include_router(governance_router, prefix="/api/v1")
app.include_router(connectors_router, prefix="/api/v1")
app.include_router(competitors_router, prefix="/api/v1")
app.include_router(features_router, prefix="/api/v1")
app.include_router(monitoring_router, prefix="/api/v1")
app.include_router(growth_router, prefix="/api/v1")
app.include_router(growth_intelligence_router, prefix="/api/v1")
app.include_router(setup_router, prefix="/api/v1")
app.include_router(feedback_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(ai_provider_router, prefix="/api/v1")
app.include_router(catalog_router, prefix="/api/v1")
app.include_router(operations_router, prefix="/api/v1")
app.include_router(orders_router, prefix="/api/v1")
app.include_router(privacy_router, prefix="/api/v1")
app.include_router(webhooks_router, prefix="/api/v1")
app.include_router(outbound_webhooks_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(qr_router, prefix="/api/v1")
app.include_router(branding_router, prefix="/api/v1")
app.include_router(customer_portal_router, prefix="/api/v1")
app.include_router(customer_care_router, prefix="/api/v1")
app.include_router(analyst_router, prefix="/api/v1")
app.include_router(actions_router, prefix="/api/v1")
app.include_router(action_tasks_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(discovery_router, prefix="/api/v1")
app.include_router(imports_router, prefix="/api/v1")
app.include_router(rafiq_router, prefix="/api/v1")


@app.get("/", tags=["meta"])
def root() -> dict[str, str]:
    return {
        "name": "Coffee Feedback Intelligence",
        "status": "foundation",
        "attribution": "Powered by Coffee Feedback Intelligence",
    }
