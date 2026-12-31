import json
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.helpers import key
from tests.seed import FIXED_NOW, MAIN_APP, OTHER_APP, generate_events

URL = "/v1/analytics/events"
PERIOD = {"start": "2026-05-17", "end": "2026-06-15"}
MOMENT = FIXED_NOW - timedelta(hours=2)

def get(client: TestClient, path: str = "", expected_status: int = 200, **params) -> dict:
    if "properties" in params:
        params["properties"] = json.dumps(params["properties"])
    response = client.get(f"{URL}{path}", params={**PERIOD, **params}, headers={"X-API-Key": key})
    assert response.status_code == expected_status, response.text
    return response.json()

def property_of(details: dict, name: str) -> dict:
    return next(item for item in details["properties"] if item["name"] == name)

def counts(items: list[dict]) -> dict:
    return {item["value"]: item["count"] for item in items}

@pytest.fixture
def event_name() -> str:
    return f"test_event_{uuid4()}"

@pytest.fixture
def seeded_events() -> list[dict]:
    """The custom events of the main app in PERIOD, computed without the database."""
    return [event for event in generate_events(FIXED_NOW)
        if event["app_id"] == MAIN_APP
        and "2026-05-17" <= event["timestamp"] < "2026-06-16"
        and event["event_name"] not in ("app_launched", "app_backgrounded")]

# MARK: Access and parameters
@pytest.mark.parametrize("path", ["", "/details", "/recent"])
def test_events_unauthorized(client: TestClient, path: str):
    params = {**PERIOD, "event_name": "view_appeared"}

    response = client.get(f"{URL}{path}", params=params, headers={"X-API-Key": "wrong key"})

    assert response.status_code == 401

@pytest.mark.parametrize("params, code", [
    ({"start": "2026-06-16"}, "invalid_event_query"),        # ends before it starts
    ({"start": "2001-01-01"}, "invalid_event_query"),        # too long
    ({"app_version": "3.2.0"}, "invalid_event_query"),       # without app_id
    ({"start": "yesterday"}, "validation_failed"),
    ({"end": "9999-12-31"}, "validation_failed"),
    ({"start": "1999-12-31"}, "validation_failed"),
    ({"timezone": "Europe/Atlantis"}, "validation_failed"),
    ({"timezone": "../../etc/passwd"}, "validation_failed"),
])
def test_events_invalid_parameters(client: TestClient, params: dict, code: str):
    response = get(client, expected_status=422, **params)

    assert response["code"] == code

@pytest.mark.parametrize("filters", [
    {"screen": {}},
    {"screen": {"values": []}},
    {"screen": {"values": [["nested"]]}},
    {"load_ms": {"values": [1], "min": 1}},
    {"load_ms": {"min": "1"}},
    {"load_ms": {"mni": 1}},
    ["screen"],
])
def test_events_invalid_property_filter(client: TestClient, filters):
    response = get(client, "/details", expected_status=422, event_name="view_appeared", properties=filters)

    assert response["code"] == "invalid_event_query"

# MARK: Event list
def test_get_events(client: TestClient, seeded_events: list[dict]):
    expected: dict[str, int] = {}
    for event in seeded_events:
        expected[event["event_name"]] = expected.get(event["event_name"], 0) + 1

    events = get(client, app_id=MAIN_APP)["events"]

    assert {event["name"]: event["count"] for event in events} == expected
    assert [event["count"] for event in events] == sorted(expected.values(), reverse=True)

def test_get_events_filter_options(client: TestClient):
    launched_versions = {event["properties"]["app_version"] for event in generate_events(FIXED_NOW)
        if event["app_id"] == OTHER_APP and event["event_name"] == "app_launched" and event["timestamp"] >= "2026-05-17"}

    of_app = get(client, app_id=OTHER_APP)["filter_options"]
    of_all_apps = get(client)["filter_options"]

    assert of_app["app_version"] == sorted(launched_versions)
    assert of_all_apps["app_version"] == []
    assert "26.5" in of_all_apps["os_version"]

def test_get_events_by_version(client: TestClient, store, make_event, event_name: str):
    launch = {"app_version": "9.9.9", "os_version": "99.1"}
    store(make_event("app_launched", MOMENT, properties=launch), make_event(event_name, MOMENT))

    matching = get(client, app_id=MAIN_APP, app_version="9.9.9", os_version="99.1")["events"]
    other_version = get(client, app_id=MAIN_APP, app_version="3.2.0")["events"]

    assert matching == [{"name": event_name, "count": 1}]
    assert event_name not in [event["name"] for event in other_version]

def test_events_period_follows_timezone(client: TestClient, store, make_event, event_name: str):
    # 23:30 UTC on June 9 is already June 10 in Berlin
    store(make_event(event_name, datetime(2026, 6, 9, 23, 30, tzinfo=timezone.utc)))
    day: dict[str, Any] = {"start": "2026-06-10", "end": "2026-06-10", "event_name": event_name}

    in_utc = get(client, "/details", **day)
    in_berlin = get(client, "/details", timezone="Europe/Berlin", **day)

    assert in_utc["total"] == 0
    assert in_berlin["total"] == 1
    assert in_berlin["timeline"]["buckets"][1] == {"start": "2026-06-10T01:00:00+02:00", "count": 1}

# MARK: Details
def test_get_details(client: TestClient, seeded_events: list[dict]):
    events = [event for event in seeded_events if event["event_name"] == "view_appeared"]

    details = get(client, "/details", app_id=MAIN_APP, event_name="view_appeared")

    assert details["total"] == details["matching"] == len(events)
    assert details["users"] == len({event["user_id"] for event in events})
    assert details["sessions"] == len({event["session_id"] for event in events})
    assert details["last_event_at"] == max(event["timestamp"] for event in events).replace("Z", ".000Z")
    assert sum(bucket["count"] for bucket in details["timeline"]["buckets"]) == len(events)

def test_get_details_unknown_event(client: TestClient):
    details = get(client, "/details", app_id=MAIN_APP, event_name="unknown")

    assert details["total"] == details["users"] == details["sessions"] == 0
    assert details["last_event_at"] is None
    assert details["properties"] == []

@pytest.mark.parametrize("start, unit, count", [
    ("2026-06-15", "hour", 24),
    ("2026-06-14", "day", 2),
    ("2026-05-02", "day", 45),
    ("2026-05-01", "week", 7),
])
def test_timeline_units(client: TestClient, start: str, unit: str, count: int):
    timeline = get(client, "/details", event_name="view_appeared", start=start)["timeline"]

    assert timeline["unit"] == unit
    assert len(timeline["buckets"]) == count
    assert timeline["buckets"][0]["start"].startswith(start)

@pytest.mark.parametrize("day, hours", [("2026-03-29", 23), ("2025-10-26", 25)])
def test_timeline_daylight_saving(client: TestClient, day: str, hours: int):
    timeline = get(client, "/details", event_name="view_appeared", start=day, end=day, timezone="Europe/Berlin")["timeline"]

    assert len(timeline["buckets"]) == hours

# MARK: Properties
@pytest.mark.parametrize("name, prop, kind, display", [
    ("view_appeared", "screen", "text", "values"),
    ("view_appeared", "load_ms", "number", "distribution"),
    ("request_failed", "status_code", "number", "values"),
    ("search_performed", "query", "text", "values"),
    ("search_performed", "has_filters", "boolean", "values"),
    ("item_opened", "item_id", "text", "unique"),
    ("purchase_completed", "receipt", "nested", "nested"),
    ("recommendation_carousel_scrolled_to_the_very_last_item", "value", "mixed", "values"),
])
def test_property_display(client: TestClient, name: str, prop: str, kind: str, display: str):
    result = property_of(get(client, "/details", app_id=MAIN_APP, event_name=name), prop)

    assert (result["kind"], result["display"]) == (kind, display)

def test_property_values(client: TestClient, seeded_events: list[dict]):
    failures = [event["properties"] for event in seeded_events if event["event_name"] == "request_failed"]

    details = get(client, "/details", app_id=MAIN_APP, event_name="request_failed")

    status_code, retry_after = property_of(details, "status_code"), property_of(details, "retry_after")
    codes = [failure["status_code"] for failure in failures]
    assert counts(status_code["values"]) == {code: codes.count(code) for code in set(codes)}
    assert retry_after["event_count"] == sum("retry_after" in failure for failure in failures)
    assert retry_after["base_count"] == len(failures)

def test_property_values_keep_their_type(client: TestClient, store, make_event, event_name: str):
    values = [True, 1, "1", None, ""]
    store(*[make_event(event_name, MOMENT, properties={"value": value}) for value in values])

    result = property_of(get(client, "/details", event_name=event_name), "value")

    assert result["kind"] == "mixed"
    assert result["kinds"] == ["boolean", "null", "number", "text"]
    returned = [item["value"] for item in result["values"]]
    assert sorted(map(json.dumps, returned)) == sorted(map(json.dumps, values))

def test_property_distribution(client: TestClient, seeded_events: list[dict]):
    loads = [event["properties"]["load_ms"] for event in seeded_events if event["event_name"] == "view_appeared"]

    numbers = property_of(get(client, "/details", app_id=MAIN_APP, event_name="view_appeared"), "load_ms")["numbers"]

    assert (numbers["min"], numbers["max"]) == (min(loads), max(loads))
    assert numbers["average"] == pytest.approx(sum(loads) / len(loads))
    for bin in numbers["bins"]:
        assert bin["count"] == sum(bin["min"] <= load and (bin["max"] is None or load < bin["max"]) for load in loads)
    assert sum(bin["count"] for bin in numbers["bins"]) == len(loads)
    assert numbers["bins"][-1]["max"] is None  # the few slowest loads

@pytest.mark.parametrize("values", [
    [value / 10 for value in range(-5, 15)],
    [0] * 5000 + list(range(1, 20)),                    # 99% are equal
    [1_760_000_000_000 + value for value in range(20)], # timestamps
    [value / 1000 for value in range(1, 20)],
])
def test_property_distribution_edges(client: TestClient, store, make_event, event_name: str, values: list):
    store(*[make_event(event_name, MOMENT, properties={"value": value}) for value in values])

    bins = property_of(get(client, "/details", event_name=event_name), "value")["numbers"]["bins"]

    assert 1 < len(bins) <= 20
    assert bins[0]["min"] <= min(values)
    for bin in bins:
        assert bin["count"] == sum(bin["min"] <= value and (bin["max"] is None or value < bin["max"]) for value in values)

@pytest.mark.parametrize("factor", [1e298, 1e-300])
def test_property_distribution_of_extreme_numbers(client: TestClient, store, make_event, event_name: str, factor: float):
    store(*[make_event(event_name, MOMENT, properties={"value": value * factor}) for value in range(-10, 10)])

    bins = property_of(get(client, "/details", event_name=event_name), "value")["numbers"]["bins"]

    assert sum(bin["count"] for bin in bins) == 20

def test_properties_that_json_cannot_represent(client: TestClient, store, make_event, event_name: str):
    store(make_event(event_name, MOMENT, properties={"infinite": float("inf"), "nan": float("nan"), "ok": 1}))

    details = get(client, "/details", event_name=event_name)
    recent = get(client, "/recent", event_name=event_name)

    assert [item["name"] for item in details["properties"]] == ["nan", "ok"]
    assert recent["events"][0]["properties"] == {"infinite": None, "nan": None, "ok": 1}

# MARK: Property filters
@pytest.fixture
def filtered_name(store, make_event, event_name: str) -> str:
    rows = [("home", 100, True), ("home", 200, False), ("detail", 200, True), ("detail", 300.5, True), ("search", 400, False)]
    store(*[make_event(event_name, MOMENT + timedelta(seconds=index), properties={"screen": screen, "load": load, "ok": ok})
        for index, (screen, load, ok) in enumerate(rows)])
    store(make_event(event_name, MOMENT + timedelta(seconds=10), properties={}))
    return event_name

@pytest.mark.parametrize("filters, matching", [
    ({}, 6),
    ({"screen": {"values": ["home"]}}, 2),
    ({"screen": {"values": ["home", "detail"]}}, 4),                    # alternatives
    ({"screen": {"values": ["home"]}, "ok": {"values": [True]}}, 1),    # both have to match
    ({"load": {"min": 200}}, 4),
    ({"load": {"max": 200}}, 1),
    ({"load": {"min": 200, "max": 300.5}}, 2),
    ({"load": {"values": [200, 300.5]}}, 3),
    ({"load": {"values": ["200"]}}, 0),
    ({"ok": {"values": [1]}}, 0),                                       # true is not 1
    ({"load": {"min": 10**30}}, 0),
    ({"missing": {"values": ["x"]}}, 0),
    ({"' OR 1=1 --": {"values": ["' OR 1=1 --"]}}, 0),
])
def test_property_filters(client: TestClient, filtered_name: str, filters: dict, matching: int):
    details = get(client, "/details", event_name=filtered_name, properties=filters)
    recent = get(client, "/recent", event_name=filtered_name, properties=filters)

    assert details["total"] == 6
    assert details["matching"] == len(recent["events"]) == matching
    assert sum(bucket["count"] for bucket in details["timeline"]["buckets"]) == matching

def test_filtered_property_keeps_its_other_values(client: TestClient, filtered_name: str):
    filters = {"screen": {"values": ["home"]}, "ok": {"values": [True]}}

    details = get(client, "/details", event_name=filtered_name, properties=filters)

    screen, ok, load = (property_of(details, name) for name in ("screen", "ok", "load"))
    assert counts(screen["values"]) == {"detail": 2, "home": 1}     # only filtered by ok
    assert counts(ok["values"]) == {True: 1, False: 1}              # only filtered by screen
    assert counts(load["values"]) == {100: 1}
    assert (screen["base_count"], ok["base_count"], load["base_count"]) == (3, 2, 1)

def test_filtered_value_stays_listed_without_matches(client: TestClient, filtered_name: str):
    filters = {"screen": {"values": ["search"]}, "ok": {"values": [True]}}

    screen = property_of(get(client, "/details", event_name=filtered_name, properties=filters), "screen")

    assert counts(screen["values"]) == {"detail": 2, "home": 1, "search": 0}

# MARK: Context
def test_context_compares_with_all_events(client: TestClient):
    details = get(client, "/details", app_id=MAIN_APP, event_name="view_appeared", properties={"load_ms": {"min": 450}})

    devices = {item["value"]: item for item in details["context"]["device_model"]}
    slow_device = devices["iPhone SE (3rd generation)"]
    assert sum(item["count"] for item in devices.values()) == details["matching"]
    assert sum(item["total"] for item in devices.values()) == details["total"]
    assert slow_device["count"] / details["matching"] > 3 * slow_device["total"] / details["total"]

def test_context_has_app_versions_only_for_one_app(client: TestClient):
    of_app = get(client, "/details", app_id=MAIN_APP, event_name="view_appeared")["context"]
    of_all_apps = get(client, "/details", event_name="view_appeared")["context"]

    assert "app_version" in of_app
    assert "app_version" not in of_all_apps

# MARK: Recent events
def test_get_recent(client: TestClient, store, make_event, event_name: str):
    launch = make_event("app_launched", MOMENT, properties={"device_model": "iPhone 17", "os_version": "26.5", "app_version": "3.2.1"})
    event = make_event(event_name, MOMENT, properties={"nested": {"list": [1, None]}})
    store(launch, event)

    recent = get(client, "/recent", event_name=event_name)

    # Exactly these fields: the user id must not be sent
    assert recent == {"has_more": False, "events": [{
        "event_id": event["event_id"].lower(), "timestamp": "2026-06-15T12:00:00.000Z",
        "session_id": event["session_id"].lower(), "app_id": MAIN_APP,
        "device_model": "iPhone 17", "os_version": "26.5", "app_version": "3.2.1",
        "properties": {"nested": {"list": [1, None]}}
    }]}

def test_get_recent_pages(client: TestClient, store, make_event, event_name: str):
    # Two events at a time share their timestamp
    store(*[make_event(event_name, MOMENT + timedelta(seconds=index // 2)) for index in range(7)])

    pages, before = [], {}
    while not pages or pages[-1]["has_more"]:
        pages.append(get(client, "/recent", event_name=event_name, limit=3, **before))
        before = {"before": pages[-1]["events"][-1]["event_id"]}

    events = [event for page in pages for event in page["events"]]
    assert [len(page["events"]) for page in pages] == [3, 3, 1]
    assert len({event["event_id"] for event in events}) == 7
    assert events == sorted(events, key=lambda event: (event["timestamp"], event["event_id"]), reverse=True)
