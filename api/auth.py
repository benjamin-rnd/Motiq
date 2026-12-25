import os
import time
import hashlib
import hmac

from dotenv import load_dotenv
from fastapi import Request, Security
from fastapi.security.api_key import APIKeyHeader

from errors import (
    InvalidAPIKeyError,
    InvalidSignatureError,
    MalformedTimestampError,
    MissingAPIKeyError,
    MissingAuthHeadersError,
    TimestampOutOfRangeError,
)

load_dotenv()

API_KEY = os.getenv("API_KEY")
API_SECRET = os.getenv("API_SECRET")

MAX_TIMESTAMP_DEVIATION_SECONDS = 300

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_credentials_configured():
    credentials = {"API_KEY": API_KEY, "API_SECRET": API_SECRET}
    missing = [name for name, value in credentials.items() if not value]
    if missing:
        raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")

def verify_api_key(key: str | None = Security(api_key_header)) -> str:
    if not key:
        raise MissingAPIKeyError()
    if not hmac.compare_digest(key.encode(), (API_KEY or "").encode()):
        raise InvalidAPIKeyError()
    return key

async def get_verified_body(request: Request) -> bytes:
    timestamp = request.headers.get("X-Timestamp")
    signature = request.headers.get("X-Signature")
    if not timestamp or not signature:
        raise MissingAuthHeadersError()

    verify_timestamp(timestamp)
    body = await request.body()
    verify_hmac_signature(signature, timestamp, body)
    return body

def verify_hmac_signature(given_signature: str, timestamp: str, body: bytes):
    expected_signature = generate_hmac_signature(timestamp, body)

    if not hmac.compare_digest(expected_signature.encode(), given_signature.encode()):
        raise InvalidSignatureError()

def verify_timestamp(timestamp: str):
    try:
        ts = int(timestamp)
    except ValueError:
        raise MalformedTimestampError() from None

    if abs(int(time.time()) - ts) > MAX_TIMESTAMP_DEVIATION_SECONDS:
        raise TimestampOutOfRangeError()

def generate_hmac_signature(timestamp: str, body: bytes) -> str:
    message = timestamp.encode() + body
    if not API_SECRET:
        raise RuntimeError("API_SECRET is not set in environment")
    return hmac.new(
        key = API_SECRET.encode(),
        msg = message,
        digestmod = hashlib.sha256
    ).hexdigest()
