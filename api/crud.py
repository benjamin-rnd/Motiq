import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from orm_models import Event as EventModel, Session as SessionModel, User as UserModel
from pydantic_schemas import Event as EventSchema
from timestamps import to_stored_format

APP_LAUNCHED = "app_launched"
APP_BACKGROUNDED = "app_backgrounded"
DEVICE_COLUMNS = ("device_model", "os_version", "app_version", "color_scheme", "orientation", "connectivity")

# MARK: Create
def create_events(db: Session, events: list[EventSchema], received_at: datetime):
    if not events:
        return

    custom_events = [event for event in events if event.event_name not in (APP_LAUNCHED, APP_BACKGROUNDED)]

    db.execute(_upsert_user(), [_user_row(event) for event in events])
    db.execute(_upsert_session(), [_session_row(event) for event in events])
    if custom_events:
        db.execute(
            insert(EventModel.__table__).on_conflict_do_nothing(index_elements=["event_id"]),
            [_event_row(event, received_at) for event in custom_events]
        )
    db.commit()

def _upsert_user():
    statement = insert(UserModel.__table__)
    return statement.on_conflict_do_update(
        index_elements=["user_id", "app_id"],
        set_={"first_seen": func.min(UserModel.first_seen, statement.excluded.first_seen)}
    )

def _upsert_session():
    statement = insert(SessionModel.__table__)
    new = statement.excluded

    def keep_known(column: str):
        return func.coalesce(getattr(SessionModel, column), new[column])

    return statement.on_conflict_do_update(
        index_elements=["session_id"],
        set_={
            "last_event_at": func.max(SessionModel.last_event_at, new.last_event_at),
            # SQLite's min() and max() return NULL if one of the values is NULL
            "started_at": func.coalesce(func.min(SessionModel.started_at, new.started_at), keep_known("started_at")),
            "ended_at": func.coalesce(func.max(SessionModel.ended_at, new.ended_at), keep_known("ended_at")),
            **{column: keep_known(column) for column in (*DEVICE_COLUMNS, "accessibility_features")}
        }
    )

def _user_row(event: EventSchema) -> dict[str, Any]:
    return {"user_id": event.user_id, "app_id": event.app_id, "first_seen": to_stored_format(event.timestamp)}

def _session_row(event: EventSchema) -> dict[str, Any]:
    timestamp = to_stored_format(event.timestamp)
    is_launch = event.event_name == APP_LAUNCHED
    device = event.properties if is_launch else {}
    return {
        "session_id": str(event.session_id),
        "user_id": event.user_id,
        "app_id": event.app_id,
        "last_event_at": timestamp,
        "started_at": timestamp if is_launch else None,
        "ended_at": timestamp if event.event_name == APP_BACKGROUNDED else None,
        **{column: _text_or_none(device.get(column)) for column in DEVICE_COLUMNS},
        "accessibility_features": _text_list_or_none(device.get("accessibility_features"))
    }

def _event_row(event: EventSchema, received_at: datetime) -> dict[str, Any]:
    return {
        "event_id": str(event.event_id),
        "session_id": str(event.session_id),
        "event_name": event.event_name,
        "timestamp": to_stored_format(event.timestamp),
        "received_at": to_stored_format(received_at),
        "properties": json.dumps(event.properties)
    }

def _text_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) else None

def _text_list_or_none(value: Any) -> str | None:
    is_text_list = isinstance(value, list) and all(isinstance(item, str) for item in value)
    return json.dumps(value) if is_text_list else None

# MARK: Read
# {"absolute": {value: count}, "percentage": {value: share}}
type Breakdown = dict[str, dict[str, int] | dict[str, float]]

def _app_filter(app_id: str | None) -> str:
    return "TRUE" if app_id is None else "app_id = :app_id"

def _days_ago(now: datetime, days: int) -> str:
    return to_stored_format(now - timedelta(days=days))

def _start_of_today(now: datetime) -> str:
    return to_stored_format(now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0))

def _with_percentages(absolute: dict[str, int]) -> Breakdown:
    total = sum(absolute.values())
    if total == 0:
        return {"absolute": {}, "percentage": {}}

    percentage = {key: round(value / total * 100, 1) for key, value in absolute.items()}
    return {"absolute": absolute, "percentage": percentage}

def get_all_app_ids(db: Session) -> list[str]:
    rows = db.execute(text("SELECT DISTINCT app_id FROM sessions ORDER BY app_id")).scalars().all()
    return list(rows)

def _count_active_users(db: Session, since: str, app_id: str | None) -> int:
    return db.execute(
        text(f"""
            SELECT count(DISTINCT user_id)
            FROM sessions
            WHERE last_event_at >= :since
            AND {_app_filter(app_id)}
        """),
        {"since": since, "app_id": app_id}
    ).scalar() or 0

def get_daily_active_users(db: Session, now: datetime, app_id: str | None = None) -> int:
    return _count_active_users(db, _start_of_today(now), app_id)

def get_monthly_active_users(db: Session, now: datetime, app_id: str | None = None) -> int:
    return _count_active_users(db, _days_ago(now, 30), app_id)

def get_new_vs_returning_users(db: Session, number_of_days: int, now: datetime, app_id: str | None = None) -> Breakdown:
    row = db.execute(
        text(f"""
            SELECT
                count(CASE WHEN first_seen >= :since THEN 1 END) AS new_users,
                count(CASE WHEN first_seen < :since THEN 1 END) AS returning_users
            FROM (
                SELECT min(first_seen) AS first_seen
                FROM users
                WHERE {_app_filter(app_id)}
                AND user_id IN (
                    SELECT user_id
                    FROM sessions
                    WHERE last_event_at >= :since
                    AND {_app_filter(app_id)}
                )
                GROUP BY user_id
            )
        """),
        {"since": _days_ago(now, number_of_days), "app_id": app_id}
    ).one()

    return _with_percentages({"new_users": row.new_users, "returning_users": row.returning_users})

def get_avg_duration_per_session(db: Session, number_of_days: int, now: datetime, app_id: str | None = None) -> float:    # Without app_backgrounded, e.g. after a crash, the session lasted at least until its last event
    return db.execute(
        text(f"""
            SELECT round(avg(duration_seconds), 1)
            FROM (
                SELECT (julianday(coalesce(ended_at, last_event_at)) - julianday(started_at)) * 86400 AS duration_seconds
                FROM sessions
                WHERE started_at >= :since
                AND {_app_filter(app_id)}
            )
            WHERE duration_seconds > 0
        """),
        {"since": _days_ago(now, number_of_days), "app_id": app_id}
    ).scalar() or 0.0

def _count_sessions(db: Session, since: str, app_id: str | None) -> int:
    return db.execute(
        text(f"""
            SELECT count(*)
            FROM sessions
            WHERE last_event_at >= :since
            AND {_app_filter(app_id)}
        """),
        {"since": since, "app_id": app_id}
    ).scalar() or 0

def get_avg_sessions(db: Session, number_of_days: int, now: datetime, app_id: str | None = None) -> float:
    return round(_count_sessions(db, _days_ago(now, number_of_days), app_id) / number_of_days, 1)

def get_sessions_today(db: Session, now: datetime, app_id: str | None = None) -> int:
    return _count_sessions(db, _start_of_today(now), app_id)

def _latest_values(column: str, app_id: str | None) -> str:
    return f"""
        SELECT value
        FROM (
            SELECT
                {column} AS value,
                ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY started_at DESC, session_id) AS recency
            FROM sessions
            WHERE started_at >= :since
            AND {column} IS NOT NULL
            AND {_app_filter(app_id)}
        )
        WHERE recency = 1
    """

def get_device_property_breakdown(db: Session, column: str, app_id: str | None = None, since: str = "") -> Breakdown:
    rows = db.execute(
        text(f"""
            SELECT value, count(*) AS total
            FROM ({_latest_values(column, app_id)})
            GROUP BY value
        """),
        {"since": since, "app_id": app_id}
    ).all()

    return _with_percentages({row.value: row.total for row in rows})

def get_accessibility_features(db: Session, app_id: str | None = None) -> Breakdown:
    rows = db.execute(
        text(f"""
            SELECT feature.value AS feature, count(*) AS total
            FROM ({_latest_values("accessibility_features", app_id)}) AS latest, json_each(latest.value) AS feature
            GROUP BY feature.value
        """),
        {"since": "", "app_id": app_id}
    ).all()

    return _with_percentages({row.feature: row.total for row in rows})

def get_app_version_breakdown(db: Session, now: datetime, app_id: str) -> Breakdown:
    return get_device_property_breakdown(db, "app_version", app_id, since=_days_ago(now, 30))
