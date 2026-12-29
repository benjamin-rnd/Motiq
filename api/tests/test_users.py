from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from tests.helpers import key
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

def test_get_dau_mau_window_is_exact(client: TestClient, store, make_event):
    # Arrange
    window_start = FIXED_NOW - timedelta(days=30)
    before = client.get("/v1/analytics/users/active", headers={"X-API-Key": key}).json()["mau"]

    # Act
    store(make_event("tapped", window_start - timedelta(milliseconds=1)))
    outside = client.get("/v1/analytics/users/active", headers={"X-API-Key": key}).json()["mau"]
    store(make_event("tapped", window_start))
    inside = client.get("/v1/analytics/users/active", headers={"X-API-Key": key}).json()["mau"]

    # Assert
    assert outside == before
    assert inside == before + 1

def test_dau_starts_at_midnight_utc(client: TestClient, store, make_event):
    # Arrange
    midnight = FIXED_NOW.replace(hour=0)
    before = client.get("/v1/analytics/users/active", headers={"X-API-Key": key}).json()["dau"]

    # Act
    store(make_event("tapped", midnight - timedelta(milliseconds=1)))
    yesterday = client.get("/v1/analytics/users/active", headers={"X-API-Key": key}).json()["dau"]
    store(make_event("tapped", midnight))
    today = client.get("/v1/analytics/users/active", headers={"X-API-Key": key}).json()["dau"]

    # Assert
    assert yesterday == before
    assert today == before + 1

def test_new_user_of_one_app_is_returning_across_all_apps(client: TestClient, store, make_event):
    # Arrange
    url = "/v1/analytics/users/new-vs-returning?days=7"
    main_url = f"{url}&app_id={MAIN_APP}"
    before_all = client.get(url, headers={"X-API-Key": key}).json()["absolute"]
    before_main = client.get(main_url, headers={"X-API-Key": key}).json()["absolute"]

    # Act
    store(
        make_event("tapped", FIXED_NOW - timedelta(days=20), app_id=OTHER_APP, session_id=str(uuid4())),
        make_event("tapped", FIXED_NOW - timedelta(days=1), app_id=MAIN_APP, session_id=str(uuid4()))
    )
    after_all = client.get(url, headers={"X-API-Key": key}).json()["absolute"]
    after_main = client.get(main_url, headers={"X-API-Key": key}).json()["absolute"]

    # Assert
    assert after_all == {**before_all, "returning_users": before_all["returning_users"] + 1}
    assert after_main == {**before_main, "new_users": before_main["new_users"] + 1}

def test_get_new_vs_returning_users(client: TestClient):
    response_last7d = client.get(f"/v1/analytics/users/new-vs-returning?days=7&app_id={MAIN_APP}", headers={"X-API-Key": key})
    response_last30d = client.get(f"/v1/analytics/users/new-vs-returning?days=30&app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response_last7d.status_code == 200
    assert response_last7d.json()["absolute"] == { "new_users": 25, "returning_users": 81 }
    assert response_last7d.json()["percentage"] == { "new_users": 23.6, "returning_users": 76.4 }
    assert response_last30d.status_code == 200
    assert response_last30d.json()["absolute"] == { "new_users": 91, "returning_users": 41 }
    assert response_last30d.json()["percentage"] == { "new_users": 68.9, "returning_users": 31.1 }
