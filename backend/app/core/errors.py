"""One error shape for the whole API: {code, message, details, request_id}."""

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.core.logging import request_id_var

log = logging.getLogger("app.error")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def not_found(what: str = "Record") -> AppError:
    return AppError(404, "not_found", f"{what} not found.")


def bad(code: str, message: str, details: Any = None) -> AppError:
    return AppError(422, code, message, details)


def conflict(code: str, message: str) -> AppError:
    return AppError(409, code, message)


def answer(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    body = {"code": code, "message": message, "details": details, "request_id": request_id_var.get()}
    return JSONResponse(jsonable_encoder(body), status_code=status)


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, e: AppError):
        return answer(e.status, e.code, e.message, e.details)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        # Never echo what was sent: it may hold a code or a location
        details = [{"field": ".".join(str(p) for p in x["loc"][1:]), "problem": x["msg"]} for x in e.errors()]
        return answer(422, "invalid_input", "Some fields are not right.", details)

    @app.exception_handler(HTTPException)
    async def http(_: Request, e: HTTPException):
        return answer(e.status_code, "http_error", str(e.detail))

    @app.exception_handler(IntegrityError)
    async def integrity(_: Request, e: IntegrityError):
        log.warning("database rule refused a change: %s", getattr(e.orig, "sqlstate", "?"))
        return answer(409, "conflict", "This clashes with existing data. Reload and try again.")

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        rid = uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unexpected error on %s %s", request.method, request.url.path)
            response = answer(500, "server_error", "Something went wrong on our side. Please try again.")
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers.setdefault("Cache-Control", "no-store")
        return response
