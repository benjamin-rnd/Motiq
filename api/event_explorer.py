import json
import math
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.orm import Session

from event_queries import EventQuery, Period, PropertyFilter
from timestamps import to_stored_format

CONTEXT_COLUMNS = ("device_model", "os_version", "app_version")
MAX_LISTED_VALUES = 50
UNIQUE_EXAMPLES = 3
# Numbers with only a few different values, such as status codes, are listed instead of averaged
MAX_LISTED_NUMBERS = 10
# Texts with more different values than this are ids if most values occur only once
MIN_UNIQUE_VALUES = 20
UNIQUE_SHARE = 0.5
BINS = 15
OUTLIER_FACTOR = 1.2
MAX_DAILY_BUCKETS = 45

# MARK: SQL
# Infinity can be stored, but not sent as JSON, so such values count as missing
_VALUES = """
    json_each(properties) AS property
    WHERE NOT (property.type = 'real' AND abs(property.value) > 1e300)
"""

_KIND = """
    CASE property.type
        WHEN 'integer' THEN 'number'
        WHEN 'real' THEN 'number'
        WHEN 'true' THEN 'boolean'
        WHEN 'false' THEN 'boolean'
        WHEN 'object' THEN 'nested'
        WHEN 'array' THEN 'nested'
        ELSE property.type
    END
"""

def _scope(query: EventQuery) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {
        "start": to_stored_format(query.period.start),
        "end": to_stored_format(query.period.end)
    }
    conditions = ["events.timestamp >= :start", "events.timestamp < :end"]
    for column in ("app_id", "app_version", "os_version"):
        value = getattr(query, column)
        if value is not None:
            conditions.append(f"sessions.{column} = :{column}")
            params[column] = value
    return " AND ".join(conditions), params

def _property_condition(name: str, filter: PropertyFilter, prefix: str) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {f"{prefix}_name": name}
    alternatives = []

    if filter.values is not None:
        for index, value in enumerate(filter.values):
            param = f"{prefix}_{index}"
            if value is None or isinstance(value, bool):
                alternatives.append(f"property.type = :{param}")
                params[param] = json.dumps(value)
            else:
                types = "('text')" if isinstance(value, str) else "('integer', 'real')"
                alternatives.append(f"(property.type IN {types} AND property.value = :{param})")
                params[param] = value
    else:
        bounds = ["property.type IN ('integer', 'real')"]
        for bound, operator in (("min", ">="), ("max", "<")):
            value = getattr(filter, bound)
            if value is not None:
                bounds.append(f"property.value {operator} :{prefix}_{bound}")
                params[f"{prefix}_{bound}"] = value
        alternatives.append(" AND ".join(bounds))

    condition = f"""EXISTS (
        SELECT 1
        FROM json_each(events.properties) AS property
        WHERE property.key = :{prefix}_name
        AND ({" OR ".join(alternatives)})
    )"""
    return condition, params

def _selected_events(event_name: str, query: EventQuery) -> tuple[str, dict[str, Any]]:
    scope, params = _scope(query)
    params["event_name"] = event_name

    failures, failed_filter = ["0"], []
    for number, (name, filter) in enumerate(query.properties.items(), start=1):
        condition, filter_params = _property_condition(name, filter, f"filter_{number}")
        params |= filter_params
        failures.append(f"(NOT {condition})")
        failed_filter.append(f"WHEN NOT {condition} THEN :filter_{number}_name")

    return f"""
        WITH selected AS MATERIALIZED (
            SELECT
                events.event_id, events.timestamp, events.session_id, events.properties,
                sessions.app_id, sessions.user_id, {", ".join(f"sessions.{column}" for column in CONTEXT_COLUMNS)},
                {" + ".join(failures)} AS failures,
                {f"CASE {' '.join(failed_filter)} END" if failed_filter else "NULL"} AS failed_filter
            FROM events
            JOIN sessions ON sessions.session_id = events.session_id
            WHERE events.event_name = :event_name
            AND {scope}
        )
    """, params

# MARK: Event list
def get_event_names(db: Session, query: EventQuery) -> list[dict[str, Any]]:
    scope, params = _scope(query)
    rows = db.execute(
        text(f"""
            SELECT events.event_name AS name, count(*) AS total
            FROM events
            JOIN sessions ON sessions.session_id = events.session_id
            WHERE {scope}
            GROUP BY events.event_name
            ORDER BY total DESC, name
        """),
        params
    ).all()
    return [{"name": row.name, "count": row.total} for row in rows]

def get_version_options(db: Session, query: EventQuery) -> dict[str, list[str]]:
    options: dict[str, list[str]] = {"app_version": [], "os_version": []}
    for column in options:
        if column == "app_version" and query.app_id is None:
            continue
        options[column] = list(db.execute(
            text(f"""
                SELECT DISTINCT {column}
                FROM sessions
                WHERE last_event_at >= :start
                AND coalesce(started_at, last_event_at) < :end
                AND {column} IS NOT NULL
                AND {"TRUE" if query.app_id is None else "app_id = :app_id"}
                ORDER BY {column}
            """),
            {"start": to_stored_format(query.period.start), "end": to_stored_format(query.period.end), "app_id": query.app_id}
        ).scalars())
    return options

# MARK: Event details
def get_event_details(db: Session, event_name: str, query: EventQuery) -> dict[str, Any]:
    selected, params = _selected_events(event_name, query)

    totals = db.execute(
        text(f"""
            {selected}
            SELECT
                count(*) AS total,
                max(timestamp) AS last_event_at,
                count(CASE WHEN failures = 0 THEN 1 END) AS matching,
                count(DISTINCT CASE WHEN failures = 0 THEN user_id END) AS users,
                count(DISTINCT CASE WHEN failures = 0 THEN session_id END) AS sessions
            FROM selected
        """),
        params
    ).one()

    return {
        "total": totals.total,
        "matching": totals.matching,
        "users": totals.users,
        "sessions": totals.sessions,
        "last_event_at": totals.last_event_at,
        "timeline": _get_timeline(db, selected, params, query.period),
        "properties": _get_properties(db, selected, params, query, totals.matching),
        "context": _get_context(db, selected, params, query)
    }

# MARK: Timeline
def _bucket_starts(period: Period) -> tuple[str, list[tuple[str, datetime]]]:
    if period.days == 1:
        hours = int((period.end - period.start) / timedelta(hours=1))
        starts = [period.start + timedelta(hours=hour) for hour in range(hours)]
        return "hour", [(start.astimezone(period.zone).isoformat(), start) for start in starts]

    unit, step = ("day", 1) if period.days <= MAX_DAILY_BUCKETS else ("week", 7)
    days = [period.first_day + timedelta(days=offset) for offset in range(0, period.days, step)]
    return unit, [(day.isoformat(), period.midnight(day)) for day in days]

def _get_timeline(db: Session, selected: str, params: dict[str, Any], period: Period) -> dict[str, Any]:
    unit, buckets = _bucket_starts(period)
    rows = db.execute(
        text(f"""
            {selected},
            buckets AS (
                SELECT key AS number, value AS start, lead(value, 1, :end) OVER (ORDER BY key) AS next_start
                FROM json_each(:bucket_starts)
            )
            SELECT buckets.number, count(selected.event_id) AS total
            FROM buckets
            LEFT JOIN selected
                ON selected.timestamp >= buckets.start
                AND selected.timestamp < buckets.next_start
                AND selected.failures = 0
            GROUP BY buckets.number
            ORDER BY buckets.number
        """),
        {**params, "bucket_starts": json.dumps([to_stored_format(start) for _, start in buckets])}
    ).all()
    return {"unit": unit, "buckets": [{"start": label, "count": row.total} for (label, _), row in zip(buckets, rows)]}

# MARK: Properties
def _get_properties(db: Session, selected: str, params: dict[str, Any], query: EventQuery, matching: int) -> list[dict[str, Any]]:
    rows = db.execute(
        text(f"""
            {selected}
            SELECT
                property.key AS name,
                {_KIND} AS kind,
                CASE WHEN property.type NOT IN ('object', 'array') THEN property.value END AS value,
                count(*) AS total,
                count(CASE WHEN failures = 0 OR (failures = 1 AND failed_filter = property.key) THEN 1 END) AS matching
            FROM selected, {_VALUES}
            GROUP BY name, kind, value
        """),
        params
    ).all()

    failed_only_rows = db.execute(
        text(f"{selected} SELECT failed_filter, count(*) AS total FROM selected WHERE failures = 1 GROUP BY failed_filter"),
        params
    ).all()
    failed_only = {row.failed_filter: row.total for row in failed_only_rows}

    groups: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        groups[row.name].append(row)

    most_common_first = sorted(groups.items(), key=lambda item: (-sum(row.total for row in item[1]), item[0]))
    return [
        _describe_property(name, group, matching + failed_only.get(name, 0), query.properties.get(name))
        for name, group in most_common_first
    ]

def _describe_property(name: str, group: list[Row], base_count: int, filter: PropertyFilter | None) -> dict[str, Any]:
    kinds = {row.kind for row in group}
    kind = _combined_kind(kinds)
    total = sum(row.total for row in group)

    result: dict[str, Any] = {
        "name": name,
        "kind": kind,
        "kinds": sorted(kinds),
        "event_count": sum(row.matching for row in group),
        "base_count": base_count,
        "distinct_count": sum(1 for row in group if row.matching > 0)
    }

    if kind == "nested":
        return {**result, "display": "nested"}
    if kind == "number" and len(group) > MAX_LISTED_NUMBERS:
        return {**result, "display": "distribution", "numbers": _describe_numbers([row for row in group if row.kind == "number"])}
    if kind == "text" and len(group) > MIN_UNIQUE_VALUES and len(group) / total > UNIQUE_SHARE:
        return {**result, "display": "unique", "values": _top_values(group, UNIQUE_EXAMPLES, filter)}
    return {**result, "display": "values", "values": _top_values(group, MAX_LISTED_VALUES, filter)}

def _combined_kind(kinds: set[str]) -> str:
    known = kinds - {"null"}
    if not known:
        return "null"
    return known.pop() if len(known) == 1 else "mixed"

def _top_values(group: list[Row], limit: int, filter: PropertyFilter | None) -> list[dict[str, Any]]:
    selected = [] if filter is None or filter.values is None else filter.values
    selected_keys = {_value_key(value) for value in selected}

    rows = sorted((row for row in group if row.kind != "nested"), key=lambda row: (-row.matching, row.kind, 0 if row.value is None else row.value))
    values = [(_typed_value(row), row.matching) for row in rows]
    listed = [
        (value, count) for index, (value, count) in enumerate(values)
        if (index < limit and count > 0) or _value_key(value) in selected_keys
    ]
    known_keys = {_value_key(value) for value, _ in listed}
    listed += [(value, 0) for value in selected if _value_key(value) not in known_keys]
    return [{"value": value, "count": count} for value, count in listed]

def _typed_value(row: Row) -> str | int | float | bool | None:
    return bool(row.value) if row.kind == "boolean" else row.value

def _value_key(value: Any) -> tuple[bool, Any]:
    """Tells True from 1, which are equal in Python."""
    return isinstance(value, bool), value

# MARK: Distribution
def _describe_numbers(group: list[Row]) -> dict[str, Any]:
    edges, is_open = _bin_edges(group)
    counts = [0] * (len(edges) if is_open else len(edges) - 1)
    for row in group:
        index = bisect_right(edges, row.value) - 1
        counts[min(max(index, 0), len(counts) - 1)] += row.matching

    matching = [row for row in group if row.matching > 0]
    event_count = sum(row.matching for row in matching)
    return {
        "min": min((row.value for row in matching), default=None),
        "average": sum(row.value * row.matching for row in matching) / event_count if event_count else None,
        "max": max((row.value for row in matching), default=None),
        "bins": [
            {"min": edges[index], "max": edges[index + 1] if index + 1 < len(edges) else None, "count": count}
            for index, count in enumerate(counts)
        ]
    }

def _bin_edges(group: list[Row]) -> tuple[list[int | float], bool]:
    rows = sorted(group, key=lambda row: row.value)
    lowest, highest = rows[0].value, rows[-1].value

    top = _percentile_99(rows)
    if top <= lowest or highest <= top * OUTLIER_FACTOR:
        top = highest

    # The step is digit * 10^exponent, kept as whole numbers so that the edges are exact
    raw_step = (top - lowest) / BINS
    exponent = math.floor(math.log10(raw_step))
    digit = next(digit for digit in (1, 2, 5, 10) if digit * 10.0 ** exponent >= raw_step or digit == 10)
    if exponent < 0 and all(isinstance(row.value, int) for row in rows):
        digit, exponent = 1, 0
    step = digit * 10.0 ** exponent

    first = math.floor(lowest / step)
    count = math.floor(top / step) - first + 1
    edges = [_multiple(first + index, digit, exponent) for index in range(count + 1)]
    if highest >= edges[-1]:
        return edges[:-1], True
    return edges, False

def _percentile_99(rows: list[Row]) -> int | float:
    remaining = 0.99 * sum(row.total for row in rows)
    for row in rows:
        remaining -= row.total
        if remaining <= 0:
            return row.value
    return rows[-1].value

def _multiple(factor: int, digit: int, exponent: int) -> int | float:
    return factor * digit * 10 ** exponent if exponent >= 0 else factor * digit / 10 ** -exponent

# MARK: Context
def _get_context(db: Session, selected: str, params: dict[str, Any], query: EventQuery) -> dict[str, list[dict[str, Any]]]:
    context = {}
    for column in CONTEXT_COLUMNS:
        if column == "app_version" and query.app_id is None:
            continue
        rows = db.execute(
            text(f"""
                {selected}
                SELECT {column} AS value, count(CASE WHEN failures = 0 THEN 1 END) AS matching, count(*) AS total
                FROM selected
                GROUP BY {column}
                ORDER BY matching DESC, total DESC, value
            """),
            params
        ).all()
        context[column] = [{"value": row.value, "count": row.matching, "total": row.total} for row in rows]
    return context

# MARK: Recent events
def get_recent_events(db: Session, event_name: str, query: EventQuery, limit: int, before: str | None) -> dict[str, Any]:
    selected, params = _selected_events(event_name, query)
    position = "" if before is None else """
        AND (timestamp, event_id) < (SELECT timestamp, event_id FROM events WHERE event_id = :before)
    """
    rows = db.execute(
        text(f"""
            {selected}
            SELECT event_id, timestamp, session_id, app_id, properties, {", ".join(CONTEXT_COLUMNS)}
            FROM selected
            WHERE failures = 0
            {position}
            ORDER BY timestamp DESC, event_id DESC
            LIMIT :limit
        """),
        {**params, "before": before, "limit": limit + 1}
    ).all()

    return {
        "events": [{**row._mapping, "properties": _parse_properties(row.properties)} for row in rows[:limit]],
        "has_more": len(rows) > limit
    }

def _parse_properties(properties: str) -> dict[str, Any]:
    # NaN and Infinity cannot be sent as JSON
    return json.loads(properties, parse_constant=lambda _: None)
