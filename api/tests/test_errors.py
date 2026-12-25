import asyncio
import json
import logging
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import auth
from auth import generate_hmac_signature
from database import get_db, get_readonly_db
from main import app
from tests.helpers import key

BATCH_URL = "/v1/events/batch"
APPS_URL = "/v1/analytics/apps"

class FailingSession:
    def __init__(self, error: Exception):
        self.error = error

    def execute(self, *args, **kwargs):
        raise self.error

    def add_all(self, *args, **kwargs):
        raise self.error

@pytest.fixture
def override(client: TestClient):
    original = dict(app.dependency_overrides)

    def _override(dependency, value):
        app.dependency_overrides[dependency] = lambda: value

    yield _override
    # teardown
    app.dependency_overrides.clear()
    app.dependency_overrides.update(original)

def signed_headers(body: bytes, timestamp: str | None = None) -> dict[str, str]:
    timestamp = timestamp or str(int(time.time()))
    return {"X-Timestamp": timestamp, "X-Signature": generate_hmac_signature(timestamp, body)}

def database_error() -> OperationalError:
    return OperationalError("SELECT secret_statement", {}, Exception("database is locked"))

# MARK: Ingestion
def test_malformed_body_without_auth_reports_missing_headers(client: TestClient):
    # Arrange
    body = b"{not json"

    # Act
    response = client.post(BATCH_URL, content=body, headers={"Content-Type": "application/json"})

    # Assert
    assert response.status_code == 401
    assert response.json() == {"code": "missing_auth_headers", "detail": "Missing authentication headers"}

def test_malformed_body_with_wrong_signature_reports_signature(client: TestClient):
    # Arrange
    headers = {**signed_headers(b"other body"), "Content-Type": "application/json"}

    # Act
    response = client.post(BATCH_URL, content=b"{not json", headers=headers)

    # Assert
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_signature"

def test_non_ascii_signature_is_invalid(client: TestClient):
    # Arrange
    headers = {"X-Timestamp": str(int(time.time())), "X-Signature": "é".encode("latin-1")}

    # Act
    response = client.post(BATCH_URL, content=b"{}", headers=headers)

    # Assert
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_signature"

def test_malformed_timestamp(client: TestClient):
    # Arrange
    headers = signed_headers(b"{}", timestamp="abc")

    # Act
    response = client.post(BATCH_URL, content=b"{}", headers=headers)

    # Assert
    assert response.status_code == 401
    assert response.json()["code"] == "malformed_timestamp"

def test_timestamp_in_the_future(client: TestClient):
    # Arrange
    headers = signed_headers(b"{}", timestamp=str(int(time.time()) + 400))

    # Act
    response = client.post(BATCH_URL, content=b"{}", headers=headers)

    # Assert
    assert response.status_code == 401
    assert response.json()["code"] == "timestamp_out_of_range"

@pytest.mark.parametrize("body, location", [
    (b"{not json", ["body"]),
    (b"{}", ["body", "events"]),
    (b'{"events": NaN}', ["body", "events"]),
])
def test_signed_invalid_body(client: TestClient, body, location):
    # Arrange
    headers = signed_headers(body)

    # Act
    response = client.post(BATCH_URL, content=body, headers=headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"
    assert response.json()["detail"][0]["loc"] == location

def test_database_error_on_ingestion_is_retryable(client: TestClient, override, event_batch_payload):
    # Arrange
    override(get_db, FailingSession(database_error()))
    body = json.dumps(event_batch_payload("database_error")).encode()

    # Act
    response = client.post(BATCH_URL, content=body, headers=signed_headers(body))

    # Assert
    assert response.status_code == 500
    assert response.json() == {"code": "database_error", "detail": "Database error"}

# MARK: Reads
@pytest.mark.parametrize("headers, code", [
    ({}, "missing_api_key"),
    ({"X-API-Key": "wrong key"}, "invalid_api_key"),
    ({"X-API-Key": "é".encode("latin-1")}, "invalid_api_key"),
])
def test_api_key_errors(client: TestClient, headers, code):
    # Act
    response = client.get(APPS_URL, headers=headers)

    # Assert
    assert response.status_code == 401
    assert response.json()["code"] == code

def test_invalid_query_parameter(client: TestClient):
    # Act
    response = client.get("/v1/analytics/users/new-vs-returning?days=x", headers={"X-API-Key": key})

    # Assert
    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"

def test_framework_errors_have_a_code(client: TestClient):
    # Act
    not_found = client.get("/unknown")
    wrong_method = client.get(BATCH_URL)

    # Assert
    assert not_found.status_code == 404
    assert not_found.json()["code"] == "not_found"
    assert wrong_method.status_code == 405
    assert wrong_method.json()["code"] == "method_not_allowed"
    assert wrong_method.headers["Allow"] == "POST"

@pytest.mark.parametrize("error, code", [
    (database_error(), "database_error"),
    (RuntimeError("internal details"), "internal_error"),
])
def test_server_errors_are_generic_and_readable_by_the_dashboard(client: TestClient, override, error, code):
    # Arrange
    override(get_readonly_db, FailingSession(error))

    # Act
    response = client.get(APPS_URL, headers={"X-API-Key": key, "Origin": "null"})

    # Assert
    assert response.status_code == 500
    assert response.json()["code"] == code
    assert "internal details" not in response.text
    assert "secret_statement" not in response.text
    assert response.headers["Access-Control-Allow-Origin"] == "null"

# MARK: Reporting
def test_errors_are_logged_without_sensitive_values(client: TestClient, caplog):
    # Arrange
    body = b'{"events": [{"event_name": "private value"}]}'
    headers = signed_headers(body)

    # Act
    with caplog.at_level(logging.WARNING, logger="motiq.errors"):
        client.post(BATCH_URL, content=body, headers=headers)

    # Assert
    messages = [record.getMessage() for record in caplog.records if record.name == "motiq.errors"]
    assert len(messages) == 1
    entry = json.loads(messages[0])
    assert entry["code"] == "validation_failed"
    assert entry["status"] == 422
    assert entry["path"] == BATCH_URL
    assert "body.events.0.user_id: missing" in entry["reason"]
    assert "private value" not in messages[0]
    assert headers["X-Signature"] not in messages[0]

def test_client_disconnect_is_not_reported_as_server_error(caplog):
    # Arrange
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "server": ("testserver", 80),
        "path": BATCH_URL,
        "root_path": "",
        "query_string": b"",
        "headers": [(b"x-timestamp", str(int(time.time())).encode()), (b"x-signature", b"signature")],
    }
    messages = iter([
        {"type": "http.request", "body": b'{"ev', "more_body": True},
        {"type": "http.disconnect"},
    ])

    async def receive():
        return next(messages)

    async def send(message):
        pass

    # Act
    with caplog.at_level(logging.WARNING, logger="motiq.errors"):
        asyncio.run(app(scope, receive, send))

    # Assert
    records = [record for record in caplog.records if record.name == "motiq.errors"]
    assert len(records) == 1
    assert json.loads(records[0].getMessage())["code"] == "client_disconnected"
    assert records[0].levelno == logging.WARNING
    assert not records[0].exc_info

# MARK: Startup
@pytest.mark.parametrize("name", ["API_KEY", "API_SECRET"])
def test_startup_fails_without_credentials(monkeypatch, name):
    # Arrange
    monkeypatch.setattr(auth, name, "")

    # Act / Assert
    with pytest.raises(RuntimeError, match=name):
        with TestClient(app):
            pass
