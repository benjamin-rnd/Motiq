import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

from tests.helpers import key

def test_get_health(client: TestClient):
    response = client.get("/health", headers={"X-API-Key": key})

    with open(Path(__file__).parent.parent / "pyproject.toml", "rb") as f:
        expected_version = tomllib.load(f)["project"]["version"]

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": expected_version}

def test_get_health_unauthorized(client: TestClient):
    response = client.get("/health", headers={"X-API-Key": "wrong key"})

    assert response.status_code == 401
