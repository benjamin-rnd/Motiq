import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from orm_models import Event as EventModel
from pydantic_schemas import EventBatch, Event as EventSchema

# MARK: Create
def create_event(db: Session, event_batch: EventBatch):
    db_events = []

    for event in event_batch.events:
        db_event = EventModel(
            event_name = event.event_name,
            user_id = event.user_id,
            session_id = event.session_id,
            app_id = event.app_id,
            timestamp = event.timestamp,
            properties = json.dumps(event.properties)
        )
        db_events.append(db_event)

    db.add_all(db_events)
    db.commit()

    # return is not needed, because after receiving events the API just answers with 201 CREATED (in case of Success)
    # return db_events

# MARK: Read
APP_FILTER = "(:app_id IS NULL OR app_id = :app_id)"

# Time windows are computed in Python and passed as parameters. Their bounds use the
# same ISO-8601 format as the stored timestamps ("2026-06-15T14:00:00Z"), so the string
# comparison in SQL is exact to the second.
def _days_ago(now: datetime, days: int) -> str:
    return (now - timedelta(days=days)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _today(now: datetime) -> str:
    return now.astimezone(timezone.utc).date().isoformat()

def get_all_app_ids(db: Session) -> list[str]:
    rows = db.execute(
        text("""
            SELECT DISTINCT app_id
            FROM events
            WHERE app_id IS NOT NULL
            ORDER BY app_id
        """)
    ).scalars().all()
    return list(rows)

def get_number_of_events_by_name(db: Session, event_name: str) -> int:
    return len(db.query(EventModel).where(EventModel.event_name == event_name).all())

def get_daily_active_users(db: Session, now: datetime, app_id: str | None = None) -> int:
    return db.execute(
        text(f"""
            SELECT count(DISTINCT user_id)
            FROM events
            WHERE date(timestamp) = :today
            AND {APP_FILTER}
        """),
        {"today": _today(now), "app_id": app_id}
    ).scalar() or 0

def get_monthly_active_users(db: Session, now: datetime, app_id: str | None = None) -> int:
    return db.execute(
        text(f"""
            SELECT count(DISTINCT user_id)
            FROM events
            WHERE timestamp >= :since
            AND {APP_FILTER}
        """),
        {"since": _days_ago(now, 30), "app_id": app_id}
    ).scalar() or 0

def get_new_vs_returning_users(db: Session, number_of_days: int, now: datetime, app_id: str | None = None) -> dict[str, dict[str, int | float]]:
    row = db.execute(
        text(f"""
            SELECT
                COUNT(DISTINCT CASE WHEN first_seen >= :since THEN user_id END) AS new_users,
                COUNT(DISTINCT CASE WHEN first_seen < :since THEN user_id END) AS returning_users
            FROM (
                SELECT user_id, min(timestamp) as first_seen
                FROM events
                WHERE {APP_FILTER}
                GROUP BY user_id
            )
            WHERE user_id IN (
                SELECT DISTINCT user_id
                FROM events
                WHERE timestamp >= :since
                AND {APP_FILTER}
            )
        """),
        {"since": _days_ago(now, number_of_days), "app_id": app_id}
    ).fetchone()

    if row is None:
        return {"absolute": {}, "percentage": {}}

    absolute: dict[str, int | float] = {
        "new_users": row.new_users,
        "returning_users": row.returning_users
    }

    total = sum(absolute.values())
    if total == 0:
        return {"absolute": {}, "percentage": {}}
    
    percentages: dict[str, int | float] = {k: round(v / total * 100, 1) for k, v in absolute.items()}

    return {"absolute": absolute,
            "percentage": percentages}

def get_avg_duration_per_session(db: Session, number_of_days: int, now: datetime, app_id: str | None = None) -> float:
    return db.execute(
        text(f"""
            SELECT round(avg(duration_seconds), 1) AS avg_duration_seconds
            FROM (
                SELECT
                    session_id,
                    (julianday(MAX(CASE WHEN event_name = "app_backgrounded" THEN timestamp END)) -
                     julianday(MIN(CASE WHEN event_name = "app_launched" THEN timestamp END))) * 86400 AS duration_seconds
                FROM events
                WHERE event_name IN ("app_launched", "app_backgrounded")
                AND timestamp >= :since
                AND {APP_FILTER}
                GROUP BY session_id
                HAVING
                    MIN(CASE WHEN event_name = "app_launched" THEN timestamp END) IS NOT NULL AND
                    MAX(CASE WHEN event_name = "app_backgrounded" THEN timestamp END) IS NOT NULL
            )
            WHERE duration_seconds > 0;
        """),
        {"since": _days_ago(now, number_of_days), "app_id": app_id}
    ).scalar() or 0.0

def get_avg_sessions(db: Session, number_of_days: int, now: datetime, app_id: str | None = None) -> float:
    return db.execute(
        text(f"""
            SELECT round(count(DISTINCT session_id) / :days, 1)
            FROM events
            WHERE timestamp >= :since
            AND {APP_FILTER}
        """),
        {"days": float(number_of_days), "since": _days_ago(now, number_of_days), "app_id": app_id}
    ).scalar() or 0.0

def get_sessions_today(db: Session, now: datetime, app_id: str | None = None) -> int:
    return db.execute(
        text(f"""
            SELECT count(DISTINCT session_id)
            FROM events
            WHERE date(timestamp) = :today
            AND {APP_FILTER}
        """),
        {"today": _today(now), "app_id": app_id}
    ).scalar() or 0

def get_property_breakdown(db: Session, property_name: str, app_id: str | None = None) -> dict[str, dict[str, int | float]]:
    rows = db.execute(
        text(f"""
            SELECT {property_name}, count(*) AS total
            FROM (
                SELECT DISTINCT user_id, json_extract(properties, "$.{property_name}") AS {property_name}
                FROM events
                WHERE event_name = "app_launched"
                AND {APP_FILTER}
            )
            GROUP BY {property_name}
        """),
        {"app_id": app_id}
    ).all()

    absolute: dict[str, int | float] = {getattr(row, property_name): row.total for row in rows}

    total = sum(absolute.values())
    if total == 0:
        return {"absolute": {}, "percentage": {}}
    
    percentages: dict[str, int | float] = {k: round(v / total * 100, 1) for k, v in absolute.items()}

    return {"absolute": absolute,
            "percentage": percentages}

def get_accessbility_features(db: Session, app_id: str | None = None) -> dict[str, dict[str, int | float]]:
    rows = db.execute(
        text(f"""
            SELECT value AS accessibility_features, count(DISTINCT user_id) AS total
            FROM events, json_each(json_extract(properties, "$.accessibility_features"))
            WHERE event_name = "app_launched"
            AND {APP_FILTER}
            GROUP BY value
        """),
        {"app_id": app_id}
    ).all()
    
    absolute: dict[str, int | float] = {row.accessibility_features: row.total for row in rows}

    total = sum(absolute.values())
    if total == 0:
        return {"absolute": {}, "percentage": {}}

    percentages: dict[str, int | float] = {k: round(v / total * 100, 1) for k, v in absolute.items()}

    return {"absolute": absolute,
            "percentage": percentages}
def get_app_version_breakdown(db: Session, now: datetime, app_id: str | None = None) -> dict[str, dict[str, int | float]]:
    # Unlike the other breakdowns, every user counts once: with the version of their last
    # app_launched. Only users active in the last 30 days count, so users who stopped using
    # the app do not keep old versions alive. Without app_id the versions of different apps
    # would mix, so they are prefixed with the app ("com.example.app 3.2.0").
    rows = db.execute(
        text(f"""
            SELECT app_version, count(*) AS total
            FROM (
                SELECT
                    CASE WHEN :app_id IS NULL AND app_id IS NOT NULL
                        THEN app_id || ' ' || json_extract(properties, "$.app_version")
                        ELSE json_extract(properties, "$.app_version")
                    END AS app_version,
                    ROW_NUMBER() OVER (PARTITION BY user_id, app_id ORDER BY timestamp DESC) AS recency
                FROM events
                WHERE event_name = "app_launched"
                AND timestamp >= :since
                AND {APP_FILTER}
            )
            WHERE recency = 1
            GROUP BY app_version
        """),
        {"since": _days_ago(now, 30), "app_id": app_id}
    ).all()

    absolute: dict[str, int | float] = {row.app_version: row.total for row in rows}

    total = sum(absolute.values())
    if total == 0:
        return {"absolute": {}, "percentage": {}}

    percentages: dict[str, int | float] = {k: round(v / total * 100, 1) for k, v in absolute.items()}

    return {"absolute": absolute,
            "percentage": percentages}
