import os
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()
key = os.getenv("API_KEY") or ""

def iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
