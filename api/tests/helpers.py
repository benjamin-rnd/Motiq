import json
import os
import time

from dotenv import load_dotenv

from auth import generate_hmac_signature

load_dotenv()
key = os.getenv("API_KEY") or ""

BATCH_URL = "/v1/events/batch"

def signed_headers(body: bytes, timestamp: str | None = None) -> dict[str, str]:
    timestamp = timestamp or str(int(time.time()))
    return {"X-Timestamp": timestamp, "X-Signature": generate_hmac_signature(timestamp, body)}

def post_events(client, *events):
    body = json.dumps({"events": events}).encode()
    return client.post(BATCH_URL, content=body, headers=signed_headers(body))
