from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from tests.helpers import key
from tests.seed import FIXED_NOW, MAIN_APP, OTHER_APP

def test_get_session_summary(client: TestClient):
    response = client.get(f"/v1/analytics/sessions/summary?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 20, "avg_sessions_last_7d": 55.1,
        "avg_sessions_last_30d": 43.7, "avg_duration_per_session_30d": 273.8 }

def test_get_session_summary_other_app(client: TestClient):
    response = client.get(f"/v1/analytics/sessions/summary?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 10, "avg_sessions_last_7d": 11.7,
        "avg_sessions_last_30d": 8.5, "avg_duration_per_session_30d": 303.4 }

def test_session_duration(client: TestClient, store, make_event):
    # Arrange
    app_id = "com.example.duration"
    start = FIXED_NOW - timedelta(hours=1)
    ended, killed, without_launch = str(uuid4()), str(uuid4()), str(uuid4())

    # Act
    store(
        make_event("app_launched", start, session_id=ended, app_id=app_id),
        make_event("app_backgrounded", start + timedelta(seconds=100), session_id=ended, app_id=app_id),
        make_event("tapped_in_background", start + timedelta(seconds=500), session_id=ended, app_id=app_id),
        # Counts until its last event
        make_event("app_launched", start, session_id=killed, app_id=app_id),
        make_event("tapped", start + timedelta(seconds=50), session_id=killed, app_id=app_id),
        # Has no known start, so it has no duration either
        make_event("tapped", start, session_id=without_launch, app_id=app_id),
        make_event("app_backgrounded", start + timedelta(seconds=900), session_id=without_launch, app_id=app_id)
    )
    response = client.get(f"/v1/analytics/sessions/summary?app_id={app_id}", headers={"X-API-Key": key})

    # Assert
    assert response.json()["avg_duration_per_session_30d"] == 75.0
    assert response.json()["sessions_today"] == 3
