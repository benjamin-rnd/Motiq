import json
import os
import time
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import text

from auth import generate_hmac_signature
from orm_models import Event
from tests.seed import FIXED_NOW, MAIN_APP, OTHER_APP

load_dotenv()
key = os.getenv("API_KEY") or ""
secret = os.getenv("API_SECRET") or ""

def iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")

def test_post_add_event_batch_success(client: TestClient, db, event_batch_payload):
    test_placeholder = "post_test_success"
    payload_bytes = json.dumps(event_batch_payload(test_placeholder), separators = (',', ':')).encode()
    timestamp = str(int(time.time()))
    signature = generate_hmac_signature(timestamp, payload_bytes)

    response = client.post(
        "/events/batch", 
        headers={
            "X-Timestamp": timestamp,
            "X-Signature": signature
            }, 
        json=event_batch_payload(test_placeholder))
    
    events = db.query(Event).filter(Event.user_id == test_placeholder).all()

    assert response.status_code == 201
    assert len(events) == 2
    assert events[0].event_name == "app_launched"
    assert events[0].timestamp == "2026-06-20T01:30:00Z"
    assert len(json.loads(events[0].properties)) == 5
    assert events[1].event_name == "button_tapped"
    assert events[1].timestamp == "2026-06-20T01:30:08Z"
    assert len(json.loads(events[1].properties)) == 3

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id = '{test_placeholder}'"))
    db.commit()

def test_post_add_event_batch_invalid_signature(client: TestClient, db, event_batch_payload):
    test_placeholder = "post_test_success_invalid_signature"
    timestamp = str(int(time.time()))
    signature = "this is a wrong signature"

    response = client.post(
        "/events/batch", 
        headers={
            "X-Timestamp": timestamp,
            "X-Signature": signature
            }, 
        json=event_batch_payload(test_placeholder))

    events = db.query(Event).filter(Event.user_id == test_placeholder).all()

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid signature"
    assert len(events) == 0

def test_post_add_event_batch_missing_header_signature(client: TestClient, db, event_batch_payload):
    test_placeholder = "post_test_missing_signature"
    timestamp = str(int(time.time()))

    response = client.post(
        "/events/batch", 
        headers={"X-Timestamp": timestamp},
        json=event_batch_payload(test_placeholder))

    events = db.query(Event).filter(Event.user_id == test_placeholder).all()

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing authentication headers"
    assert len(events) == 0

def test_post_add_event_batch_missing_header_timestamp(client: TestClient, db, event_batch_payload):
    test_placeholder = "post_test_missing_timestamp"
    payload_bytes = json.dumps(event_batch_payload(test_placeholder), separators = (',', ':')).encode()
    timestamp = str(int(time.time()))
    signature = generate_hmac_signature(timestamp, payload_bytes)

    response = client.post(
        "/events/batch", 
        headers={"X-Signature": signature},
        json=event_batch_payload(test_placeholder))

    events = db.query(Event).filter(Event.user_id == test_placeholder).all()

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing authentication headers"
    assert len(events) == 0

def test_post_add_event_batch_expired_timestamp(client: TestClient, db, event_batch_payload):
    test_placeholder = "post_test_expired_timestamp"
    payload_bytes = json.dumps(event_batch_payload(test_placeholder), separators = (',', ':')).encode()

    expired_timestamp = str(int(time.time()) - 301)
    signature = generate_hmac_signature(expired_timestamp, payload_bytes)

    response = client.post(
        "/events/batch",
        headers={
            "X-Timestamp": expired_timestamp,
            "X-Signature": signature
            }, 
        json=event_batch_payload(test_placeholder))
    
    events = db.query(Event).filter(Event.user_id == test_placeholder).all()

    assert response.status_code == 401
    assert response.json()["detail"] == "Expired timestamp"
    assert len(events) == 0

def test_get_health(client: TestClient):
    response = client.get("/health", headers={"X-API-Key": key})

    with open(Path(__file__).parent.parent / "pyproject.toml", "rb") as f:
        expected_version = tomllib.load(f)["project"]["version"]

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": expected_version}

def test_get_health_unauthorized(client: TestClient):
    response = client.get("/health", headers={"X-API-Key": "wrong key"})

    assert response.status_code == 401

def test_analytics_unauthorized(client: TestClient):
    response = client.get("/analytics/users/active", headers={"X-API-Key": "wrong key"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid API Key"

def test_get_dau_mau_success(client: TestClient):
    response = client.get(f"/analytics/users/active?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"dau": 17, "mau": 132}

def test_get_new_vs_returning_users(client: TestClient):
    response_last7d = client.get(f"/analytics/users/new-vs-returning?days=7&app_id={MAIN_APP}", headers={"X-API-Key": key})
    response_last30d = client.get(f"/analytics/users/new-vs-returning?days=30&app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response_last7d.status_code == 200
    assert response_last7d.json()["absolute"] == { "new_users": 25, "returning_users": 81 }
    assert response_last7d.json()["percentage"] == { "new_users": 23.6, "returning_users": 76.4 }
    assert response_last30d.status_code == 200
    assert response_last30d.json()["absolute"] == { "new_users": 91, "returning_users": 41 }
    assert response_last30d.json()["percentage"] == { "new_users": 68.9, "returning_users": 31.1 }

def test_get_session_summary(client: TestClient):
    response = client.get(f"/analytics/sessions/summary?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 20, "avg_sessions_last_7d": 55.1,
        "avg_sessions_last_30d": 43.7, "avg_duration_per_session_30d": 275.2 }

def test_get_device_breakdown(client: TestClient):
    response = client.get(f"/analytics/devices/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json()["absolute"] == {
        "iPad (10th generation)": 7,
        "iPad Air (5th generation)": 4,
        "iPhone 13": 12,
        "iPhone 14": 12,
        "iPhone 15": 20,
        "iPhone 15 Pro": 16,
        "iPhone 16": 14,
        "iPhone 16 Pro": 12,
        "iPhone 16e": 6,
        "iPhone 17": 7,
        "iPhone 17 Pro": 14,
        "iPhone 17 Pro Max": 6,
        "iPhone Air": 3,
        "iPhone SE (3rd generation)": 5
    }
    assert response.json()["percentage"] == {
        "iPad (10th generation)": 5.1,
        "iPad Air (5th generation)": 2.9,
        "iPhone 13": 8.7,
        "iPhone 14": 8.7,
        "iPhone 15": 14.5,
        "iPhone 15 Pro": 11.6,
        "iPhone 16": 10.1,
        "iPhone 16 Pro": 8.7,
        "iPhone 16e": 4.3,
        "iPhone 17": 5.1,
        "iPhone 17 Pro": 10.1,
        "iPhone 17 Pro Max": 4.3,
        "iPhone Air": 2.2,
        "iPhone SE (3rd generation)": 3.6
    }

def test_get_environment_breakdown(client: TestClient):
    response = client.get(f"/analytics/environment/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json()["os_version"]["absolute"] == {
        "17.7": 4, "18.6.2": 12, "18.7": 26, "26.3": 22, "26.4.1": 43, "26.5": 31
    }
    assert response.json()["os_version"]["percentage"] == {
        "17.7": 2.9, "18.6.2": 8.7, "18.7": 18.8, "26.3": 15.9, "26.4.1": 31.2, "26.5": 22.5
    }
    assert response.json()["color_scheme"]["absolute"] == { "dark": 46, "light": 92 }
    assert response.json()["color_scheme"]["percentage"] == { "dark": 33.3, "light": 66.7 }
    assert response.json()["orientation"]["absolute"] == { "landscape": 61, "portrait": 132 }
    assert response.json()["orientation"]["percentage"] == { "landscape": 31.6, "portrait": 68.4 }
    assert response.json()["connectivity"]["absolute"] == { "cellular": 94, "wifi": 135 }
    assert response.json()["connectivity"]["percentage"] == { "cellular": 41.0, "wifi": 59.0 }
    assert response.json()["accessibility_features"]["absolute"] == {
        "bold_text": 13, "darker_system_colors": 3, "reduce_motion": 9, "reduce_transparency": 7, "voice_over": 2
    }
    assert response.json()["accessibility_features"]["percentage"] == {
        "bold_text": 38.2, "darker_system_colors": 8.8, "reduce_motion": 26.5, "reduce_transparency": 20.6, "voice_over": 5.9
    }

def test_get_app_version_breakdown(client: TestClient):
    # Every user active in the last 30 days counts once, with their current version
    response = client.get(f"/analytics/app-versions/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json()["absolute"] == { "3.1.0": 10, "3.1.4": 25, "3.2.0": 74, "3.2.1": 23 }
    assert response.json()["percentage"] == { "3.1.0": 7.6, "3.1.4": 18.9, "3.2.0": 56.1, "3.2.1": 17.4 }
    assert sum(response.json()["absolute"].values()) == 132  # the monthly active users

def test_get_app_version_breakdown_counts_current_version_only(client: TestClient, db):
    test_placeholder = "app_version_test_updated_user"
    for moment, version in [(FIXED_NOW - timedelta(days=3), "3.2.0"), (FIXED_NOW - timedelta(hours=1), "3.2.1")]:
        db.add(Event(event_name="app_launched", user_id=test_placeholder, session_id=f"{test_placeholder}-{version}",
            app_id=MAIN_APP, timestamp=iso(moment), properties=json.dumps({"app_version": version})))
    db.commit()

    response = client.get(f"/analytics/app-versions/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id = '{test_placeholder}'"))
    db.commit()

    assert response.json()["absolute"] == { "3.1.0": 10, "3.1.4": 25, "3.2.0": 74, "3.2.1": 24 }

def test_get_app_version_breakdown_other_app(client: TestClient):
    response = client.get(f"/analytics/app-versions/breakdown?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json()["absolute"] == { "1.4.0": 1, "1.4.1": 7, "1.4.2": 28 }

def test_get_app_version_breakdown_requires_app_id(client: TestClient):
    # Versions of different apps must not mix
    response = client.get("/analytics/app-versions/breakdown", headers={"X-API-Key": key})

    assert response.status_code == 422

def test_get_apps(client: TestClient):
    response = client.get("/analytics/apps", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"apps": [MAIN_APP, OTHER_APP]}

def test_get_apps_ignores_events_without_app_id(client: TestClient, db):
    test_placeholder = "apps_test_without_app_id"
    db.add(Event(event_name="app_launched", user_id=test_placeholder, session_id=test_placeholder,
        app_id=None, timestamp="2026-06-20T01:30:00Z", properties="{}"))
    db.commit()

    response = client.get("/analytics/apps", headers={"X-API-Key": key})

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id = '{test_placeholder}'"))
    db.commit()

    assert response.status_code == 200
    assert response.json() == {"apps": [MAIN_APP, OTHER_APP]}

def test_get_apps_unauthorized(client: TestClient):
    response = client.get("/analytics/apps", headers={"X-API-Key": "wrong key"})

    assert response.status_code == 401

def test_get_dau_mau_other_app(client: TestClient):
    response = client.get(f"/analytics/users/active?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"dau": 8, "mau": 36}

def test_get_dau_mau_all_apps(client: TestClient):
    response = client.get("/analytics/users/active", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"dau": 25, "mau": 158}

def test_get_dau_mau_all_apps_includes_events_without_app_id(client: TestClient, db):
    test_placeholder = "dau_test_without_app_id"
    db.add(Event(event_name="app_launched", user_id=test_placeholder, session_id=test_placeholder,
        app_id=None, timestamp=iso(FIXED_NOW - timedelta(hours=1)), properties="{}"))
    db.commit()

    response_all = client.get("/analytics/users/active", headers={"X-API-Key": key})
    response_main = client.get(f"/analytics/users/active?app_id={MAIN_APP}", headers={"X-API-Key": key})

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id = '{test_placeholder}'"))
    db.commit()

    assert response_all.json() == {"dau": 26, "mau": 159}
    assert response_main.json() == {"dau": 17, "mau": 132}

def test_get_dau_mau_window_is_exact(client: TestClient, db):
    inside, outside = "mau_test_inside", "mau_test_outside"
    window_start = FIXED_NOW - timedelta(days=30)
    for user_id, moment in [(inside, window_start + timedelta(seconds=1)), (outside, window_start - timedelta(seconds=1))]:
        db.add(Event(event_name="app_launched", user_id=user_id, session_id=user_id,
            app_id=MAIN_APP, timestamp=iso(moment), properties="{}"))
    db.commit()

    response = client.get(f"/analytics/users/active?app_id={MAIN_APP}", headers={"X-API-Key": key})

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id IN ('{inside}', '{outside}')"))
    db.commit()

    assert response.json()["mau"] == 133

def test_get_session_summary_other_app(client: TestClient):
    response = client.get(f"/analytics/sessions/summary?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 10, "avg_sessions_last_7d": 11.7,
        "avg_sessions_last_30d": 8.5, "avg_duration_per_session_30d": 307.3 }

def test_get_environment_breakdown_other_app(client: TestClient):
    response = client.get(f"/analytics/environment/breakdown?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json()["color_scheme"]["absolute"] == { "dark": 21, "light": 19 }
    assert response.json()["accessibility_features"]["absolute"] == {
        "bold_text": 1, "reduce_motion": 2, "voice_over": 1
    }

def test_get_analytics_unknown_app(client: TestClient):
    response = client.get("/analytics/sessions/summary?app_id=com.example.unknown", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 0, "avg_sessions_last_7d": 0.0,
        "avg_sessions_last_30d": 0.0, "avg_duration_per_session_30d": 0.0 }

def test_get_analytics_empty_app_id(client: TestClient):
    response = client.get("/analytics/users/active?app_id=", headers={"X-API-Key": key})

    assert response.status_code == 422
