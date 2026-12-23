from fastapi.testclient import TestClient
from sqlalchemy import text

from orm_models import Event
from tests.helpers import key
from tests.seed import MAIN_APP, OTHER_APP

def test_get_apps(client: TestClient):
    response = client.get("/v1/analytics/apps", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"apps": [MAIN_APP, OTHER_APP]}

def test_get_apps_ignores_events_without_app_id(client: TestClient, db):
    test_placeholder = "apps_test_without_app_id"
    db.add(Event(event_name="app_launched", user_id=test_placeholder, session_id=test_placeholder,
        app_id=None, timestamp="2026-06-20T01:30:00Z", properties="{}"))
    db.commit()

    response = client.get("/v1/analytics/apps", headers={"X-API-Key": key})

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id = '{test_placeholder}'"))
    db.commit()

    assert response.status_code == 200
    assert response.json() == {"apps": [MAIN_APP, OTHER_APP]}

def test_get_apps_unauthorized(client: TestClient):
    response = client.get("/v1/analytics/apps", headers={"X-API-Key": "wrong key"})

    assert response.status_code == 401

def test_get_analytics_unknown_app(client: TestClient):
    response = client.get("/v1/analytics/sessions/summary?app_id=com.example.unknown", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 0, "avg_sessions_last_7d": 0.0,
        "avg_sessions_last_30d": 0.0, "avg_duration_per_session_30d": 0.0 }

def test_get_analytics_empty_app_id(client: TestClient):
    response = client.get("/v1/analytics/users/active?app_id=", headers={"X-API-Key": key})

    assert response.status_code == 422
