import json
import logging
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from orm_models import Event, Session, User
from tests.helpers import BATCH_URL, post_events, signed_headers
from tests.seed import FIXED_NOW, MAIN_APP

START = FIXED_NOW - timedelta(hours=1)

DEVICE = {
    "device_model": "iPhone 15",
    "os_version": "26.4",
    "app_version": "1.2.0",
    "color_scheme": "dark",
    "orientation": "portrait",
    "connectivity": "wifi"
}

@pytest.fixture
def stored(db, user_id):
    def _stored(model):
        db.expire_all()
        query = db.query(model)
        if model is Event:
            query = query.join(Session, Event.session_id == Session.session_id).order_by(Event.timestamp)
            return query.filter(Session.user_id == user_id).all()
        return query.filter(model.user_id == user_id).all()
    return _stored

# MARK: Storage
def test_batch_is_stored_as_user_session_and_event(client: TestClient, stored, make_event, user_id):
    # Arrange
    launch = make_event("app_launched", START, properties={**DEVICE, "accessibility_features": ["bold_text"]})
    tapped = make_event("tapped", START + timedelta(milliseconds=8123), properties={"screen": "home", "count": 3})
    background = make_event("app_backgrounded", START + timedelta(seconds=60))

    # Act
    response = post_events(client, launch, tapped, background)

    # Assert
    [user], [session], [event] = stored(User), stored(Session), stored(Event)
    assert response.status_code == 201
    assert (user.app_id, user.first_seen) == (MAIN_APP, "2026-06-15T13:00:00.000Z")
    assert session.session_id == launch["session_id"].lower()
    assert session.started_at == "2026-06-15T13:00:00.000Z"
    assert session.ended_at == "2026-06-15T13:01:00.000Z"
    assert session.last_event_at == "2026-06-15T13:01:00.000Z"
    assert {column: getattr(session, column) for column in DEVICE} == DEVICE
    assert json.loads(session.accessibility_features) == ["bold_text"]
    assert event.event_id == tapped["event_id"].lower()
    assert event.event_name == "tapped"
    assert event.timestamp == "2026-06-15T13:00:08.123Z"
    assert event.received_at == "2026-06-15T14:00:00.000Z"
    assert json.loads(event.properties) == {"screen": "home", "count": 3}

def test_repeated_batch_changes_nothing(client: TestClient, stored, make_event):
    # Arrange
    batch = [make_event("app_launched", START, properties=DEVICE), make_event("tapped", START + timedelta(seconds=5))]
    post_events(client, *batch)

    # Act
    response = post_events(client, *batch)

    # Assert
    [session] = stored(Session)
    assert response.status_code == 201
    assert len(stored(User)) == 1
    assert len(stored(Event)) == 1
    assert session.started_at == "2026-06-15T13:00:00.000Z"
    assert session.device_model == "iPhone 15"

def test_same_event_twice_in_one_batch_is_stored_once(client: TestClient, stored, make_event):
    # Arrange
    event = make_event("tapped", START)

    # Act
    response = post_events(client, event, event)

    # Assert
    assert response.status_code == 201
    assert len(stored(Event)) == 1

@pytest.mark.parametrize("order", [(0, 1, 2), (2, 1, 0), (1, 0, 2)])
def test_events_can_arrive_in_any_order(client: TestClient, stored, make_event, order):
    # Arrange
    events = [
        make_event("app_launched", START, properties=DEVICE),
        make_event("tapped", START + timedelta(seconds=5)),
        make_event("app_backgrounded", START + timedelta(seconds=60))
    ]

    # Act
    for index in order:
        post_events(client, events[index])

    # Assert
    [user], [session] = stored(User), stored(Session)
    assert user.first_seen == "2026-06-15T13:00:00.000Z"
    assert session.started_at == "2026-06-15T13:00:00.000Z"
    assert session.ended_at == "2026-06-15T13:01:00.000Z"
    assert session.last_event_at == "2026-06-15T13:01:00.000Z"
    assert session.device_model == "iPhone 15"

def test_launch_with_unusable_properties_is_still_a_session(client: TestClient, stored, make_event):
    # Arrange
    properties = {"device_model": 15, "os_version": None, "app_version": "1.2.0", "accessibility_features": "bold_text"}

    # Act
    response = post_events(client, make_event("app_launched", START, properties=properties))

    # Assert
    [session] = stored(Session)
    assert response.status_code == 201
    assert session.started_at == "2026-06-15T13:00:00.000Z"
    assert session.app_version == "1.2.0"
    assert session.device_model is None
    assert session.os_version is None
    assert session.accessibility_features is None

def test_empty_batch_is_accepted(client: TestClient):
    # Act
    response = post_events(client)

    # Assert
    assert response.status_code == 201

def test_deleting_a_user_deletes_their_sessions_and_events(client: TestClient, db, stored, make_event, user_id):
    # Arrange
    session_id = make_event("tapped", START)["session_id"].lower()
    post_events(client, make_event("app_launched", START), make_event("tapped", START))

    # Act
    db.execute(delete(User).where(User.user_id == user_id))
    db.commit()

    # Assert
    assert stored(Session) == []
    assert db.query(Event).filter(Event.session_id == session_id).count() == 0

# MARK: Timestamps
@pytest.mark.parametrize("sent, expected", [
    ("2026-06-15T13:00:08Z", "2026-06-15T13:00:08.000Z"),
    ("2026-06-15T13:00:08.5Z", "2026-06-15T13:00:08.500Z"),
    ("2026-06-15T13:00:08.123999Z", "2026-06-15T13:00:08.123Z"),
    ("2026-06-15T15:00:08.123+02:00", "2026-06-15T13:00:08.123Z"),
])
def test_timestamps_are_stored_in_one_format(client: TestClient, stored, make_event, sent, expected):
    # Act
    post_events(client, make_event("tapped", START, timestamp=sent))

    # Assert
    assert [event.timestamp for event in stored(Event)] == [expected]

def test_slightly_fast_clock_is_accepted(client: TestClient, stored, make_event):
    # Act
    response = post_events(client, make_event("tapped", FIXED_NOW + timedelta(minutes=5)))

    # Assert
    assert response.status_code == 201
    assert len(stored(Event)) == 1

# MARK: Invalid events
@pytest.mark.parametrize("field, value, error", [
    ("event_id", "not a uuid", "uuid_parsing"),
    ("session_id", "session-1", "uuid_parsing"),
    ("app_id", None, "string_type"),
    ("app_id", "", "string_too_short"),
    ("timestamp", "yesterday", "datetime_from_date_parsing"),
    ("timestamp", "2026-06-15T13:00:00", "timezone_aware"),
    ("timestamp", "0001-01-01T00:00:00+02:00", "timestamp_out_of_range"),
    ("timestamp", "2026-06-15T14:05:00.001Z", "timestamp_in_future"),
])
def test_invalid_event_does_not_affect_the_others(client: TestClient, stored, make_event, caplog, field, value, error):
    # Arrange
    valid = make_event("valid", START)
    invalid = make_event("private name", START, **{field: value})

    # Act
    with caplog.at_level(logging.WARNING, logger="motiq.errors"):
        response = post_events(client, invalid, valid)

    # Assert
    [message] = [record.getMessage() for record in caplog.records if record.name == "motiq.errors"]
    entry = json.loads(message)
    assert response.status_code == 201
    assert [event.event_name for event in stored(Event)] == ["valid"]
    assert entry["code"] == "events_rejected"
    assert entry["reason"] == f"1 rejected; body.events.0.{field}: {error}"
    assert "private name" not in message

def test_batch_without_a_valid_event_is_rejected(client: TestClient, stored, make_event):
    # Act
    response = post_events(client, make_event("tapped", START, app_id=""), "not an event")

    # Assert
    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"
    assert [error["loc"] for error in response.json()["detail"]] == [["body", "events", 0, "app_id"], ["body", "events", 1]]
    assert stored(User) == []

# MARK: Authentication
@pytest.mark.parametrize("change, code", [
    ({"X-Signature": "wrong"}, "invalid_signature"),
    ({"X-Signature": None}, "missing_auth_headers"),
    ({"X-Timestamp": None}, "missing_auth_headers"),
])
def test_unauthenticated_batch_is_not_stored(client: TestClient, stored, make_event, change, code):
    # Arrange
    body = json.dumps({"events": [make_event("tapped", START)]}).encode()
    headers = {name: value for name, value in {**signed_headers(body), **change}.items() if value is not None}

    # Act
    response = client.post(BATCH_URL, content=body, headers=headers)

    # Assert
    assert response.status_code == 401
    assert response.json()["code"] == code
    assert stored(User) == []

def test_expired_signature_is_not_stored(client: TestClient, stored, make_event):
    # Arrange
    body = json.dumps({"events": [make_event("tapped", START)]}).encode()

    # Act
    response = client.post(BATCH_URL, content=body, headers=signed_headers(body, timestamp=str(int(time.time()) - 301)))

    # Assert
    assert response.status_code == 401
    assert response.json()["code"] == "timestamp_out_of_range"
    assert stored(User) == []
