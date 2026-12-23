from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from orm_models import Event
from tests.helpers import iso, key
from tests.seed import FIXED_NOW, MAIN_APP, OTHER_APP

def test_analytics_unauthorized(client: TestClient):
    response = client.get("/v1/analytics/users/active", headers={"X-API-Key": "wrong key"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid API Key"

def test_get_dau_mau_success(client: TestClient):
    response = client.get(f"/v1/analytics/users/active?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"dau": 17, "mau": 132}

def test_get_dau_mau_other_app(client: TestClient):
    response = client.get(f"/v1/analytics/users/active?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"dau": 8, "mau": 36}

def test_get_dau_mau_all_apps(client: TestClient):
    response = client.get("/v1/analytics/users/active", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"dau": 25, "mau": 158}

def test_get_dau_mau_all_apps_includes_events_without_app_id(client: TestClient, db):
    test_placeholder = "dau_test_without_app_id"
    db.add(Event(event_name="app_launched", user_id=test_placeholder, session_id=test_placeholder,
        app_id=None, timestamp=iso(FIXED_NOW - timedelta(hours=1)), properties="{}"))
    db.commit()

    response_all = client.get("/v1/analytics/users/active", headers={"X-API-Key": key})
    response_main = client.get(f"/v1/analytics/users/active?app_id={MAIN_APP}", headers={"X-API-Key": key})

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

    response = client.get(f"/v1/analytics/users/active?app_id={MAIN_APP}", headers={"X-API-Key": key})

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id IN ('{inside}', '{outside}')"))
    db.commit()

    assert response.json()["mau"] == 133

def test_get_new_vs_returning_users(client: TestClient):
    response_last7d = client.get(f"/v1/analytics/users/new-vs-returning?days=7&app_id={MAIN_APP}", headers={"X-API-Key": key})
    response_last30d = client.get(f"/v1/analytics/users/new-vs-returning?days=30&app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response_last7d.status_code == 200
    assert response_last7d.json()["absolute"] == { "new_users": 25, "returning_users": 81 }
    assert response_last7d.json()["percentage"] == { "new_users": 23.6, "returning_users": 76.4 }
    assert response_last30d.status_code == 200
    assert response_last30d.json()["absolute"] == { "new_users": 91, "returning_users": 41 }
    assert response_last30d.json()["percentage"] == { "new_users": 68.9, "returning_users": 31.1 }
