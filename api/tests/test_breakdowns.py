import json
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from orm_models import Event
from tests.helpers import iso, key
from tests.seed import FIXED_NOW, MAIN_APP, OTHER_APP

def test_get_device_breakdown(client: TestClient):
    response = client.get(f"/v1/analytics/devices/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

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
    response = client.get(f"/v1/analytics/environment/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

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

def test_get_environment_breakdown_other_app(client: TestClient):
    response = client.get(f"/v1/analytics/environment/breakdown?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json()["color_scheme"]["absolute"] == { "dark": 21, "light": 19 }
    assert response.json()["accessibility_features"]["absolute"] == {
        "bold_text": 1, "reduce_motion": 2, "voice_over": 1
    }

def test_get_app_version_breakdown(client: TestClient):
    response = client.get(f"/v1/analytics/app-versions/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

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

    response = client.get(f"/v1/analytics/app-versions/breakdown?app_id={MAIN_APP}", headers={"X-API-Key": key})

    # teardown
    db.execute(text(f"DELETE FROM events WHERE user_id = '{test_placeholder}'"))
    db.commit()

    assert response.json()["absolute"] == { "3.1.0": 10, "3.1.4": 25, "3.2.0": 74, "3.2.1": 24 }

def test_get_app_version_breakdown_other_app(client: TestClient):
    response = client.get(f"/v1/analytics/app-versions/breakdown?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json()["absolute"] == { "1.4.0": 1, "1.4.1": 7, "1.4.2": 28 }

def test_get_app_version_breakdown_requires_app_id(client: TestClient):
    response = client.get("/v1/analytics/app-versions/breakdown", headers={"X-API-Key": key})

    assert response.status_code == 422
