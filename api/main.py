import tomllib
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, Depends, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sqlalchemy.orm import Session

import crud
import event_explorer
from auth import get_verified_body, verify_api_key, verify_credentials_configured
from database import Base, engine, get_db, get_readonly_db
from errors import register_error_handling, report_rejected_events
from event_queries import EventQuery, get_event_query, get_filtered_event_query
from pydantic_schemas import Event, EventBatch

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    verify_credentials_configured()
    Base.metadata.create_all(bind = engine)
    yield
    # shutdown

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

register_error_handling(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["null"],
    allow_methods=["GET"],
    allow_headers=["X-API-Key"],
)

v1 = APIRouter(prefix="/v1")

def get_now() -> datetime:
    return datetime.now(timezone.utc)

Now = Annotated[datetime, Depends(get_now)]

# MARK: POST
def get_verified_events(request: Request, received_at: Now, body: bytes = Depends(get_verified_body)) -> list[Event]:
    try:
        batch = EventBatch.model_validate_json(body)
    except ValidationError as exc:
        raise RequestValidationError(_with_location(exc, "body")) from None

    events, errors = [], []
    for index, item in enumerate(batch.events):
        try:
            events.append(Event.model_validate(item, context={"received_at": received_at}))
        except ValidationError as exc:
            errors += _with_location(exc, "body", "events", index)

    if errors and not events:
        raise RequestValidationError(errors)
    if errors:
        report_rejected_events(request, len(batch.events) - len(events), errors)
    return events

def _with_location(exc: ValidationError, *location: str | int) -> list[dict]:
    return [{**error, "loc": (*location, *error["loc"])} for error in exc.errors()]

@v1.post("/events/batch", status_code=status.HTTP_201_CREATED)
def add_event_batch(received_at: Now, events: list[Event] = Depends(get_verified_events), db: Session = Depends(get_db)):
    crud.create_events(db, events, received_at)

# MARK: GET
@app.get("/health", status_code=status.HTTP_200_OK)
def check_health(key: str = Depends(verify_api_key)):
    with open(Path(__file__).parent / "pyproject.toml", "rb") as f:
        VERSION = tomllib.load(f)["project"]["version"]
    return {"status": "ok", "version": VERSION}

AppId = Annotated[str | None, Query(min_length=1, description="Only count events of this app")]
RequiredAppId = Annotated[str, Query(min_length=1, description="Only count events of this app")]

@v1.get("/analytics/apps", status_code=status.HTTP_200_OK)
def get_apps(db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return {"apps": crud.get_all_app_ids(db)}

@v1.get("/analytics/users/active", status_code=status.HTTP_200_OK)
def get_dau_mau(now: Now, app_id: AppId = None, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return {"dau": crud.get_daily_active_users(db, now, app_id),
            "mau": crud.get_monthly_active_users(db, now, app_id)}

@v1.get("/analytics/users/new-vs-returning", status_code=status.HTTP_200_OK)
def get_new_vs_returning_users(days: int, now: Now, app_id: AppId = None, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return crud.get_new_vs_returning_users(db, days, now, app_id)

@v1.get("/analytics/sessions/summary", status_code=status.HTTP_200_OK)
def get_session_summary(now: Now, app_id: AppId = None, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return {
        "sessions_today": crud.get_sessions_today(db, now, app_id),
        "avg_sessions_last_7d": crud.get_avg_sessions(db, 7, now, app_id),
        "avg_sessions_last_30d": crud.get_avg_sessions(db, 30, now, app_id),
        "avg_duration_per_session_30d": crud.get_avg_duration_per_session(db, 30, now, app_id)
    }

@v1.get("/analytics/devices/breakdown", status_code=status.HTTP_200_OK)
def get_device_breakdown(app_id: AppId = None, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return crud.get_device_property_breakdown(db, "device_model", app_id)

@v1.get("/analytics/app-versions/breakdown", status_code=status.HTTP_200_OK)
def get_app_version_breakdown(now: Now, app_id: RequiredAppId, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return crud.get_app_version_breakdown(db, now, app_id)

@v1.get("/analytics/environment/breakdown", status_code=status.HTTP_200_OK)
def get_environment_breakdown(app_id: AppId = None, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return {
        "os_version": crud.get_device_property_breakdown(db, "os_version", app_id),
        "color_scheme": crud.get_device_property_breakdown(db, "color_scheme", app_id),
        "orientation": crud.get_device_property_breakdown(db, "orientation", app_id),
        "connectivity": crud.get_device_property_breakdown(db, "connectivity", app_id),
        "accessibility_features": crud.get_accessibility_features(db, app_id)
    }

ScopedQuery = Annotated[EventQuery, Depends(get_event_query)]
FilteredQuery = Annotated[EventQuery, Depends(get_filtered_event_query)]

@v1.get("/analytics/events", status_code=status.HTTP_200_OK)
def get_events(query: ScopedQuery, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return {"events": event_explorer.get_event_names(db, query),
            "filter_options": event_explorer.get_version_options(db, query)}

@v1.get("/analytics/events/details", status_code=status.HTTP_200_OK)
def get_event_details(event_name: str, query: FilteredQuery, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return event_explorer.get_event_details(db, event_name, query)

@v1.get("/analytics/events/recent", status_code=status.HTTP_200_OK)
def get_recent_events(event_name: str, query: FilteredQuery, limit: Annotated[int, Query(ge=1, le=100)] = 20, before: str | None = None,
                      db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return event_explorer.get_recent_events(db, event_name, query, limit, before)

app.include_router(v1)
