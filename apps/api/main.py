from fastapi import FastAPI

from cfi.api.routes.health import router as health_router

app = FastAPI(
    title="Coffee Feedback Intelligence API",
    version="0.1.0",
    description="Feedback → Intelligence → Action → Improvement",
)
app.include_router(health_router, prefix="/api/v1")


@app.get("/", tags=["meta"])
def root() -> dict[str, str]:
    return {
        "name": "Coffee Feedback Intelligence",
        "status": "foundation",
        "attribution": "Powered by Coffee Feedback Intelligence",
    }
