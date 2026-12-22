"""The API. Every module adds its router here."""

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core import errors, limits, logging
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.attendance.router import router as attendance
from app.modules.attendance.schemas import PunchIn
from app.modules.audit.router import router as audit
from app.modules.company.router import router as company
from app.modules.employees.router import router as employees
from app.modules.faces import engine as faces_engine
from app.modules.faces.router import router as faces
from app.modules.identity.router import router as identity
from app.modules.leave.router import router as leave
from app.modules.notify.router import router as notify
from app.modules.reports.router import router as reports
from app.modules.watch.router import router as watch
from app.modules.workplace.router import router as workplace

logging.setup()
settings = get_settings()
docs = None if settings.production else "/docs"
app = FastAPI(
    title="KJS People API",
    version="0.1.0",
    docs_url=docs,
    redoc_url=None,
    openapi_url=None if settings.production else "/openapi.json",
)
errors.install(app)
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )

v1 = APIRouter(prefix="/v1")
for router in (
    identity,
    company,
    employees,
    workplace,
    attendance,
    leave,
    faces,
    reports,
    notify,
    audit,
    watch,
):
    v1.include_router(router)
app.include_router(v1)


@app.get("/health/live", tags=["health"])
async def live() -> dict[str, bool]:
    return {"ok": True}


@app.get("/health/ready", tags=["health"])
async def ready() -> JSONResponse:
    state = {"database": False, "limits": False, "face_models": faces_engine.ready()}
    try:
        async with SessionLocal() as db:
            await db.execute(text("SELECT 1"))
        state["database"] = True
        state["limits"] = await limits.ping()
    except Exception:  # noqa: S110  the answer says which part is down
        pass
    return JSONResponse(state, status_code=200 if all(state.values()) else 503)


def openapi() -> dict:
    """The punch travels as JSON inside a form, so FastAPI doesn't list its fields. The apps need them."""
    if app.openapi_schema is None:
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
        schema["components"]["schemas"]["PunchIn"] = PunchIn.model_json_schema()
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = openapi  # type: ignore[method-assign]
