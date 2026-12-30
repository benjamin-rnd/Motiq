from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Self
from zoneinfo import ZoneInfo

from fastapi import Depends, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr, TypeAdapter, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from errors import InvalidEventQueryError

MAX_PERIOD_DAYS = 3660
MAX_PROPERTY_FILTERS = 20

# MARK: Property filters
# SQLite stores integers in 64 bits, larger ones become floats
StoredInt = Annotated[StrictInt, Field(ge=-2**63, le=2**63 - 1)]
FiniteFloat = Annotated[StrictFloat, Field(allow_inf_nan=False)]
Number = StoredInt | FiniteFloat
PropertyValue = StrictBool | Number | StrictStr | None

class PropertyFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: Annotated[list[PropertyValue], Field(min_length=1, max_length=100)] | None = None
    min: Number | None = None
    max: Number | None = None

    @model_validator(mode="after")
    def _validate_kind(self) -> Self:
        has_range = self.min is not None or self.max is not None
        if has_range == (self.values is not None):
            raise PydanticCustomError("invalid_property_filter", "Use either values or min and max")
        return self

property_filters = TypeAdapter(Annotated[dict[str, PropertyFilter], Field(max_length=MAX_PROPERTY_FILTERS)])

# MARK: Period
def _validate_timezone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ValueError, OSError, KeyError):
        raise PydanticCustomError("unknown_timezone", "Unknown time zone") from None
    return name

Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 1, 1))]

@dataclass(frozen=True)
class Period:
    first_day: date
    last_day: date
    zone: ZoneInfo

    @property
    def days(self) -> int:
        return (self.last_day - self.first_day).days + 1

    @property
    def start(self) -> datetime:
        return self.midnight(self.first_day)

    @property
    def end(self) -> datetime:
        return self.midnight(self.last_day + timedelta(days=1))

    def midnight(self, day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=self.zone).astimezone(timezone.utc)

# MARK: Query
@dataclass(frozen=True)
class EventQuery:
    period: Period
    app_id: str | None = None
    app_version: str | None = None
    os_version: str | None = None
    properties: dict[str, PropertyFilter] = field(default_factory=dict)

def get_event_query(
    start: Day,
    end: Day,
    timezone: Annotated[str, Query(), AfterValidator(_validate_timezone)] = "UTC",
    app_id: Annotated[str | None, Query(min_length=1)] = None,
    app_version: str | None = None,
    os_version: str | None = None
) -> EventQuery:
    period = Period(start, end, ZoneInfo(timezone))
    if not 1 <= period.days <= MAX_PERIOD_DAYS:
        raise InvalidEventQueryError(f"The period must have 1 to {MAX_PERIOD_DAYS} days")
    if app_version is not None and app_id is None:
        raise InvalidEventQueryError("app_version requires app_id")
    return EventQuery(period, app_id, app_version, os_version)

def get_filtered_event_query(
    query: Annotated[EventQuery, Depends(get_event_query)],
    properties: Annotated[str, Query(description="JSON object with a PropertyFilter per property name")] = "{}"
) -> EventQuery:
    try:
        filters = property_filters.validate_json(properties)
    except ValidationError:
        raise InvalidEventQueryError("properties is not a valid property filter") from None
    return replace(query, properties=filters)
