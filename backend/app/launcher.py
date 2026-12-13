"""Start live services only when configured; otherwise expose safe setup status."""

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .config import settings


def create_app():
    missing = settings().live_setup_errors()
    if not missing:
        from .main import app

        return app
    app = FastAPI(title="LifeGuard AI — configuration required")

    @app.get("/api/health")
    def health():
        return {"status": "configuration_required", "demo": False, "configured": False, "missing": missing}

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def unavailable(path: str):
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Live services are not configured. Fill in the local .env file and restart the backend."
            },
        )

    return app
