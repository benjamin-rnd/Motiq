from datetime import datetime, timedelta, timezone
from typing import Annotated, Any
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, ValidationInfo
from pydantic_core import PydanticCustomError

MAX_FUTURE_DEVIATION = timedelta(minutes=5)

def _validate_timestamp(timestamp: datetime, info: ValidationInfo[dict[str, datetime]]) -> datetime:
    try:
        timestamp = timestamp.astimezone(timezone.utc)
    except OverflowError:
        raise PydanticCustomError("timestamp_out_of_range", "Timestamp is outside the supported range") from None

    if timestamp > info.context["received_at"] + MAX_FUTURE_DEVIATION:
        raise PydanticCustomError("timestamp_in_future", "Timestamp is in the future")
    return timestamp

class Event(BaseModel):
    event_id: UUID
    event_name: str
    user_id: str
    session_id: UUID
    app_id: Annotated[str, Field(min_length=1)]
    timestamp: Annotated[AwareDatetime, AfterValidator(_validate_timestamp)]
    properties: dict[str, Any] = {}

class EventBatch(BaseModel):
    events: list[Any]
