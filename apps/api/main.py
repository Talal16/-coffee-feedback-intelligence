from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from cfi.api.routes.assistant import router as assistant_router
from cfi.api.routes.feedback import router as feedback_router
from cfi.api.routes.health import router as health_router
from cfi.api.routes.imports import router as imports_router
from cfi.api.routes.operations import router as operations_router
from cfi.api.routes.qr import router as qr_router
from cfi.core.bootstrap import create_schema
from cfi.core.config import get_settings

app = FastAPI(
    title="Coffee Feedback Intelligence API",
    version="0.2.0",
    description="Feedback → Intelligence → Action → Improvement",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in get_settings().cfi_cors_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.on_event("startup")
def startup() -> None:
    create_schema()


app.include_router(health_router, prefix="/api/v1")
app.include_router(feedback_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(operations_router, prefix="/api/v1")
app.include_router(qr_router, prefix="/api/v1")
app.include_router(imports_router, prefix="/api/v1")


@app.get("/", tags=["meta"])
def root() -> dict[str, str]:
    return {
        "name": "Coffee Feedback Intelligence",
        "status": "foundation",
        "attribution": "Powered by Coffee Feedback Intelligence",
    }
