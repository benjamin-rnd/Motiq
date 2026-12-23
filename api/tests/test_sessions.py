from fastapi.testclient import TestClient

from tests.helpers import key
from tests.seed import MAIN_APP, OTHER_APP

def test_get_session_summary(client: TestClient):
    response = client.get(f"/v1/analytics/sessions/summary?app_id={MAIN_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 20, "avg_sessions_last_7d": 55.1,
        "avg_sessions_last_30d": 43.7, "avg_duration_per_session_30d": 275.2 }

def test_get_session_summary_other_app(client: TestClient):
    response = client.get(f"/v1/analytics/sessions/summary?app_id={OTHER_APP}", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == { "sessions_today": 10, "avg_sessions_last_7d": 11.7,
        "avg_sessions_last_30d": 8.5, "avg_duration_per_session_30d": 307.3 }
