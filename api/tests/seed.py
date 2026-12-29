"""Sample data for the tests and for local development (seed_dev_db.py).

The events are generated, but deterministic: a fixed random seed and the same `now`
always give the same events. The tests use FIXED_NOW, so their expected numbers never
change; local development uses the current time.

The data imitates two apps of one vendor, with the property values the SDK really
sends:
- users arrive over HISTORY_DAYS days, longer than the 30-day window, so that window 
    holds returning users too
- each user has a device, OS version, color scheme and accessibility settings, and an
    engagement level that decides how often they come back
- a session is app_launched, some view_appeared/button_tapped events and, unless the app
    was killed, app_backgrounded
- some users use both apps: they share the IDFV, so their user_id is the same
- each app has a release history; users update to a new version after a few days,
    or weeks if they turned off automatic updates
"""

import math
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

import crud
from orm_models import User as UserModel
from pydantic_schemas import Event

# The "now" of the tests: conftest.py overrides main.get_now with it.
# A Monday afternoon, so "today" already has activity.
FIXED_NOW = datetime(2026, 6, 15, 14, 0, tzinfo=timezone.utc)

MAIN_APP = "com.example.app"
OTHER_APP = "com.example.other"

RANDOM_SEED = 20260615
HISTORY_DAYS = 45
MAIN_APP_USERS = 140
OTHER_APP_USERS = 40
SHARED_USERS = 12               # of OTHER_APP's users, also use MAIN_APP

KILLED_SESSION_SHARE = 0.04     # sessions without app_backgrounded
MAX_SESSIONS_PER_DAY = 5

# MARK: Value distributions
# (value, weight)
DEVICES = [
    ("iPhone 17 Pro", 10), ("iPhone 17 Pro Max", 6), ("iPhone 17", 8), ("iPhone Air", 3),
    ("iPhone 16 Pro", 9), ("iPhone 16", 10), ("iPhone 16e", 4),
    ("iPhone 15 Pro", 8), ("iPhone 15", 9), ("iPhone 14", 8), ("iPhone 13", 7),
    ("iPhone SE (3rd generation)", 3),
    ("iPad (10th generation)", 3), ("iPad Air (5th generation)", 3),
]
OS_VERSIONS = [("26.5", 30), ("26.4.1", 25), ("26.3", 10), ("18.7", 15), ("18.6.2", 10), ("17.7", 3)]
# Devices sold with iOS 26 cannot run anything older
IOS_26_ONLY_DEVICES = ("iPhone 17", "iPhone Air")

DARK_MODE_SHARE = 0.42
ACCESSIBILITY_FEATURES = [
    ("bold_text", 0.08), ("darker_system_colors", 0.03), ("reduce_motion", 0.06),
    ("reduce_transparency", 0.04), ("voice_over", 0.01),
]

# (name, weight, chance to return on a given day, days after the first visit they keep coming back)
ENGAGEMENT_LEVELS = [
    ("power",   10, 0.70, HISTORY_DAYS),
    ("regular", 30, 0.35, HISTORY_DAYS),
    ("casual",  35, 0.12, HISTORY_DAYS),
    ("churned", 25, 0.30, 3),
]

# Hour of day (UTC) a session starts at: little at night, most in the evening
HOUR_WEIGHTS = [1, 1, 1, 1, 1, 1, 2, 4, 6, 6, 5, 5, 6, 6, 5, 5, 6, 7, 9, 10, 10, 8, 5, 2]
MEDIAN_SESSION_SECONDS = 210
MIN_SESSION_SECONDS = 15
MAX_SESSION_SECONDS = 45 * 60
SECONDS_PER_CUSTOM_EVENT = 40

# Days until a user installs a new app version: a few days with automatic updates,
# weeks for the users who turned them off
MEAN_UPDATE_LAG_DAYS = 3
MANUAL_UPDATE_SHARE = 0.10
MANUAL_UPDATE_LAG_DAYS = (20, 60)

@dataclass(frozen=True)
class AppProfile:
    app_id: str
    screens: list[str]
    buttons: list[tuple[str, str]]  # (button_id, screen)
    releases: list[tuple[str, int]] # (version, released days ago), oldest first

    def version_on(self, days_ago: int, first_seen: int, update_lag: float) -> str:
        """The version a user runs on a day: the newest one out by then that they
        installed with the app, or updated to update_lag days after its release."""
        installed = [version for version, released in self.releases
            if released >= days_ago and (released >= first_seen or released - update_lag >= days_ago)]
        return installed[-1]

APPS = {
    MAIN_APP: AppProfile(
        MAIN_APP,
        screens=["home", "search", "detail", "favorites", "settings"],
        buttons=[("search_button", "home"), ("filter_button", "search"),
            ("add_to_favorites", "detail"), ("share_button", "detail")],
        releases=[("3.0.2", 60), ("3.1.0", 38), ("3.1.4", 24), ("3.2.0", 10), ("3.2.1", 2)],
    ),
    OTHER_APP: AppProfile(
        OTHER_APP,
        screens=["dashboard", "editor", "library", "settings"],
        buttons=[("new_document", "dashboard"), ("export_button", "editor"),
            ("import_button", "library")],
        releases=[("1.3.0", 70), ("1.4.0", 40), ("1.4.1", 30), ("1.4.2", 12)],
    ),
}

@dataclass(frozen=True)
class User:
    user_id: str
    device_model: str
    os_version: str
    color_scheme: str
    accessibility_features: list[str]
    wifi_share: float

    @property
    def is_ipad(self) -> bool:
        return self.device_model.startswith("iPad")

# MARK: Generation
def _pick(rng: random.Random, weighted: list[tuple[str, int]]) -> str:
    values, weights = zip(*weighted)
    return rng.choices(values, weights=weights)[0]

def _uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4)).upper()

def _timestamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")

def _make_user(rng: random.Random) -> User:
    device = _pick(rng, DEVICES)
    os_versions = OS_VERSIONS
    if device.startswith(IOS_26_ONLY_DEVICES):
        os_versions = [(v, w) for v, w in OS_VERSIONS if v.startswith("26.")]
    return User(
        user_id=_uuid(rng),
        device_model=device,
        os_version=_pick(rng, os_versions),
        color_scheme="dark" if rng.random() < DARK_MODE_SHARE else "light",
        accessibility_features=[name for name, share in ACCESSIBILITY_FEATURES if rng.random() < share],
        wifi_share=1.0 if device.startswith("iPad") else rng.uniform(0.5, 0.95),
    )

def _session_events(rng: random.Random, app: AppProfile, user: User, launch: datetime,
                    duration: int, app_version: str) -> list[dict]:
    session_id = _uuid(rng)
    end = launch + timedelta(seconds=duration)

    landscape_share = 0.6 if user.is_ipad else 0.05
    properties = {
        "device_model": user.device_model,
        "os_version": user.os_version,
        "app_version": app_version,
        "color_scheme": user.color_scheme,
        "orientation": "landscape" if rng.random() < landscape_share else "portrait",
        "connectivity": "wifi" if rng.random() < user.wifi_share else "cellular",
        "accessibility_features": user.accessibility_features,
    }

    def event(name: str, moment: datetime, props: dict) -> dict:
        return {"event_name": name, "user_id": user.user_id, "session_id": session_id,
                "app_id": app.app_id, "timestamp": _timestamp(moment), "properties": props}

    events = [event("app_launched", launch, properties)]

    custom_count = duration // SECONDS_PER_CUSTOM_EVENT + rng.randint(0, 2)
    offsets = sorted(rng.randint(1, max(1, duration - 1)) for _ in range(custom_count))
    for offset in offsets:
        moment = launch + timedelta(seconds=offset)
        if rng.random() < 0.6:
            events.append(event("view_appeared", moment, {"screen": rng.choice(app.screens)}))
        else:
            button_id, screen = rng.choice(app.buttons)
            events.append(event("button_tapped", moment, {"button_id": button_id, "screen": screen}))

    if rng.random() >= KILLED_SESSION_SHARE:
        events.append(event("app_backgrounded", end, {}))
    return events

def _app_usage(rng: random.Random, app: AppProfile, user: User, now: datetime) -> list[dict]:
    _, _, return_chance, active_days = rng.choices(
        ENGAGEMENT_LEVELS, weights=[level[1] for level in ENGAGEMENT_LEVELS])[0]
    first_seen = rng.randint(0, HISTORY_DAYS - 1)  # days ago
    if rng.random() < MANUAL_UPDATE_SHARE:
        update_lag = rng.uniform(*MANUAL_UPDATE_LAG_DAYS)
    else:
        update_lag = rng.expovariate(1 / MEAN_UPDATE_LAG_DAYS)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    events: list[dict] = []
    for days_ago in range(first_seen, -1, -1):
        days_since_first = first_seen - days_ago
        is_first_day = days_since_first == 0
        if not is_first_day and (days_since_first > active_days or rng.random() >= return_chance):
            continue

        sessions = 1
        while sessions < MAX_SESSIONS_PER_DAY and rng.random() < 0.35:
            sessions += 1

        day_start = today - timedelta(days=days_ago)
        for _ in range(sessions):
            hour = rng.choices(range(24), weights=HOUR_WEIGHTS)[0]
            launch = day_start + timedelta(hours=hour, seconds=rng.randint(0, 3599))
            duration = round(rng.lognormvariate(math.log(MEDIAN_SESSION_SECONDS), 0.75))
            duration = min(max(duration, MIN_SESSION_SECONDS), MAX_SESSION_SECONDS)
            # Today's sessions must have ended already
            if launch + timedelta(seconds=duration) > now:
                continue
            app_version = app.version_on(days_ago, first_seen, update_lag)
            events += _session_events(rng, app, user, launch, duration, app_version)
    return events

def generate_events(now: datetime) -> list[dict]:
    rng = random.Random(RANDOM_SEED)
    main_users = [_make_user(rng) for _ in range(MAIN_APP_USERS)]
    other_users = rng.sample(main_users, SHARED_USERS) + \
        [_make_user(rng) for _ in range(OTHER_APP_USERS - SHARED_USERS)]

    events: list[dict] = []
    for user in main_users:
        events += _app_usage(rng, APPS[MAIN_APP], user, now)
    for user in other_users:
        events += _app_usage(rng, APPS[OTHER_APP], user, now)

    # A separate generator, so the ids do not influence the other values
    id_rng = random.Random(RANDOM_SEED)
    return [{"event_id": _uuid(id_rng), **event} for event in events]

# MARK: Seeding
def seed(db: Session, now: datetime) -> None:
    """Replaces all data with the sample data, generated relative to `now` and stored like a batch from the SDK."""
    events = [Event.model_validate(event, context={"received_at": now}) for event in generate_events(now)]

    db.execute(delete(UserModel))
    db.commit()
    crud.create_events(db, events, received_at=now)
