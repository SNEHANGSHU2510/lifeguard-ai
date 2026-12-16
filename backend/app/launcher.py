"""Check live configuration and database migrations before enabling sign-in."""

from pathlib import Path

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from .config import settings


def database_status(database_url: str) -> str:
    """Read the revision only; never create or modify live tables automatically."""
    engine = None
    try:
        expected = set(ScriptDirectory(str(Path(__file__).resolve().parents[1] / "migrations")).get_heads())
        kwargs = {"connect_args": {"connect_timeout": 5}} if database_url.startswith("postgresql") else {}
        engine = create_engine(database_url, **kwargs)
        with engine.connect() as connection:
            current = set(MigrationContext.configure(connection).get_current_heads())
        return "ok" if current == expected else "database_migration_required"
    except (SQLAlchemyError, CommandError, ImportError, OSError, ValueError):
        return "database_unavailable"
    finally:
        if engine is not None:
            engine.dispose()


def create_app():
    config = settings()
    missing = config.live_setup_errors()
    if missing:
        status = "configuration_required"
        detail = "Live services are not configured. Fill in the local .env file and restart the backend."
    elif not config.demo_mode and (status := database_status(config.database_url)) != "ok":
        detail = (
            "The database is not at the required migration revision. Back up your database, run Alembic upgrade head from backend, and restart LifeGuard."
            if status == "database_migration_required"
            else "Could not check your database. Check DATABASE_URL and the database connection, then restart LifeGuard."
        )
    else:
        from .main import app

        return app

    app = FastAPI(title="LifeGuard AI — setup required")

    @app.get("/api/health")
    def health():
        return {"status": status, "demo": False, "configured": False, "missing": missing, "detail": detail}

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def unavailable(path: str):
        return JSONResponse(status_code=503, content={"detail": detail})

    return app
