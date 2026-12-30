import json
import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("motiq.errors")

# MARK: Error types
class MotiqError(Exception):
    status_code: int = 500
    code: str = "internal_error"
    detail: str = "Internal server error"

class MissingAuthHeadersError(MotiqError):
    status_code = 401
    code = "missing_auth_headers"
    detail = "Missing authentication headers"

class MalformedTimestampError(MotiqError):
    status_code = 401
    code = "malformed_timestamp"
    detail = "X-Timestamp is not a Unix timestamp in seconds"

class TimestampOutOfRangeError(MotiqError):
    status_code = 401
    code = "timestamp_out_of_range"
    detail = "Timestamp differs too much from the server time"

class InvalidSignatureError(MotiqError):
    status_code = 401
    code = "invalid_signature"
    detail = "Invalid signature"

class MissingAPIKeyError(MotiqError):
    status_code = 401
    code = "missing_api_key"
    detail = "Missing API Key"

class InvalidAPIKeyError(MotiqError):
    status_code = 401
    code = "invalid_api_key"
    detail = "Invalid API Key"

class InvalidEventQueryError(MotiqError):
    status_code = 422
    code = "invalid_event_query"

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail

# MARK: Reporting
def report_error(request: Request, status_code: int, code: str, reason: str | None = None, exc: Exception | None = None):
    entry = {"code": code, "status": status_code, "method": request.method, "path": request.url.path}
    if reason is not None:
        entry["reason"] = reason

    level = logging.ERROR if status_code >= 500 else logging.WARNING
    logger.log(level, json.dumps(entry), exc_info=exc)

def report_rejected_events(request: Request, count: int, errors: list[dict]):
    report_error(request, 201, "events_rejected", f"{count} rejected; {_describe(errors)}")

def _describe(errors: list[dict]) -> str:
    return "; ".join(f"{'.'.join(map(str, error['loc']))}: {error['type']}" for error in errors[:5])

def _error_response(status_code: int, code: str, detail, headers=None) -> JSONResponse:
    return JSONResponse({"code": code, "detail": detail}, status_code=status_code, headers=headers)

# MARK: Handlers
def handle_motiq_error(request: Request, exc: MotiqError) -> JSONResponse:
    report_error(request, exc.status_code, exc.code)
    return _error_response(exc.status_code, exc.code, exc.detail)

def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = HTTPStatus(exc.status_code).name.lower()
    report_error(request, exc.status_code, code)
    return _error_response(exc.status_code, code, exc.detail, exc.headers)

def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    report_error(request, 422, "validation_failed", _describe(errors))
    return _error_response(422, "validation_failed", jsonable_encoder(errors))

def handle_database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    report_error(request, 500, "database_error", type(exc).__name__, exc)
    return _error_response(500, "database_error", "Database error")

def handle_client_disconnect(request: Request, exc: ClientDisconnect) -> JSONResponse:
    report_error(request, 400, "client_disconnected")
    return _error_response(400, "client_disconnected", "Client disconnected")

class UnexpectedErrorMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracked_send(message: Message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception as exc:
            if response_started:
                raise
            report_error(Request(scope), MotiqError.status_code, MotiqError.code, type(exc).__name__, exc)
            response = _error_response(MotiqError.status_code, MotiqError.code, MotiqError.detail)
            await response(scope, receive, send)

def register_error_handling(app: FastAPI):
    app.exception_handler(MotiqError)(handle_motiq_error)
    app.exception_handler(StarletteHTTPException)(handle_http_exception)
    app.exception_handler(RequestValidationError)(handle_validation_error)
    app.exception_handler(SQLAlchemyError)(handle_database_error)
    app.exception_handler(ClientDisconnect)(handle_client_disconnect)
    app.add_middleware(UnexpectedErrorMiddleware)
