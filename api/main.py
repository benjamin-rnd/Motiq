import tomllib
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, Request, Depends, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import crud
from auth import verify_api_key, verify_hmac_signature, verify_timestamp
from database import Base, engine, get_db, get_readonly_db
from orm_models import Event
from pydantic_schemas import EventBatch

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    Base.metadata.create_all(bind = engine)
    yield
    # shutdown

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["null"],
    allow_methods=["GET"],
    allow_headers=["X-API-Key"],
)

v1 = APIRouter(prefix="/v1")

# MARK: POST
@v1.post("/events/batch", status_code=status.HTTP_201_CREATED)
async def add_event_batch(request: Request, batch: EventBatch, db: Session = Depends(get_db)):
    timestamp = request.headers.get("X-Timestamp")
    signature = request.headers.get("X-Signature")
    if not timestamp or not signature:
        raise HTTPException(status_code=401, detail="Missing authentication headers")

    timestamp_valid = verify_timestamp(timestamp)
    if timestamp_valid == False:
        raise HTTPException(status_code=401, detail="Expired timestamp")

    raw_body = await request.body()

    signature_valid = verify_hmac_signature(signature, timestamp, raw_body)
    if signature_valid == False:
        raise HTTPException(status_code=401, detail="Invalid signature")
    else:
        crud.create_event(db, batch)

# MARK: GET
@app.get("/health", status_code=status.HTTP_200_OK)
def check_health(key: str = Depends(verify_api_key)):
    with open(Path(__file__).parent / "pyproject.toml", "rb") as f:
        VERSION = tomllib.load(f)["project"]["version"]
    return {"status": "ok", "version": VERSION}

AppId = Annotated[str | None, Query(min_length=1, description="Only count events of this app")]
RequiredAppId = Annotated[str, Query(min_length=1, description="Only count events of this app")]

def get_now() -> datetime:
    return datetime.now(timezone.utc)

Now = Annotated[datetime, Depends(get_now)]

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
    return crud.get_property_breakdown(db, "device_model", app_id)

@v1.get("/analytics/app-versions/breakdown", status_code=status.HTTP_200_OK)
def get_app_version_breakdown(now: Now, app_id: RequiredAppId, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return crud.get_app_version_breakdown(db, now, app_id)

@v1.get("/analytics/environment/breakdown", status_code=status.HTTP_200_OK)
def get_environment_breakdown(app_id: AppId = None, db: Session = Depends(get_readonly_db), key: str = Depends(verify_api_key)):
    return {
        "os_version": crud.get_property_breakdown(db, "os_version", app_id),
        "color_scheme": crud.get_property_breakdown(db, "color_scheme", app_id),
        "orientation": crud.get_property_breakdown(db, "orientation", app_id),
        "connectivity": crud.get_property_breakdown(db, "connectivity", app_id),
        "accessibility_features": crud.get_accessbility_features(db, app_id)
    }

app.include_router(v1)
