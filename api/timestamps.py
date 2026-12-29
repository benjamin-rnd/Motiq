from datetime import datetime, timezone

def to_stored_format(moment: datetime) -> str:
    """UTC with exactly three fractional digits, e.g. 2026-06-20T01:30:08.123Z."""
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
