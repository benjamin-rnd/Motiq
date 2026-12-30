# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

Motiq is a self-hosted, privacy-friendly analytics system for iOS apps. There are three independent components in one repo, with no shared build:

- `sdk/`: Swift package (iOS 16+, Swift 6 language mode) that apps embed to track events. Its `Package.swift` and `Package.resolved` are at the repo root, because SwiftPM cannot load a Git dependency from a subdirectory; the targets point into `sdk/` via `path`
- `api/`: FastAPI + SQLite server that receives events and serves aggregated analytics
- `dashboard/`: static HTML/CSS/vanilla JS page (Chart.js vendored, no build step) that reads the analytics endpoints

## Commands

Bootstrap once with `config/setup.sh`. It points `core.hooksPath` at `config/hooks/` and runs `uv sync --locked` in `api/`. The `pre-push` hook runs the API tests, but only when `api/` differs from `origin/main`.

API (run from `api/`; Python 3.14, managed with `uv`):

```bash
uv sync                                                   # install deps (incl. dev group)
uv run uvicorn main:app --host 127.0.0.1 --port 8000      # run server
uv run pytest tests/                                      # all tests (what CI runs, with --locked)
uv run pytest tests/test_users.py::test_get_dau_mau_success  # single test
uv run python seed_dev_db.py                              # WIPES database.db and fills it with sample data
```

- **Working directory matters:** the DB URL is the relative path `sqlite:///./database.db`, so the server and scripts must run from `api/`.
- **Required env vars:** `API_KEY` and `API_SECRET` are loaded with `python-dotenv` (see `.env.example` at the repo root). Tests read them too, and CI injects them from GitHub secrets.

SDK (run from the repo root): the package imports UIKit, so it builds only for iOS. Use Xcode or `xcodebuild` with an iOS Simulator destination, not plain `swift build` on macOS. Run the tests with:

```bash
xcodebuild test -scheme Motiq -destination 'platform=iOS Simulator,name=iPhone 17'
```

The only Xcode scheme, `Motiq`, builds the package and runs the tests. It is checked in under `.swiftpm/xcode/xcshareddata/`; the rest of `.swiftpm/` is ignored.

SDK tests (`sdk/Tests/MotiqTests/`) use Swift Testing and run without a host app. CI (`.github/workflows/sdk-ci.yml`) runs them only when `sdk/`, `Package.swift`, `Package.resolved` or the workflow itself changes, on `macos-26` with that image's default Xcode, which can be older than the local one. There is roughly one test file per source file; `TestSupport.swift` holds the shared fakes (`FakeTransport`, `Gate`, `TemporaryStore`) and `Motiq.make`. `HTTPEventTransportTests` stubs the server with a `URLProtocol`. Not covered yet: the lifecycle events.

Dashboard: open `index.html` directly from disk. Base URL and API key are entered in the settings dialog (gear icon) and kept in `localStorage`. As an optional default, copy `dashboard/config.js.example` to `dashboard/config.js` (gitignored) and set `apiKey`/`baseUrl`. A saved setting overrides `config.js`, and a setting saved with its default value is removed from `localStorage`, so `config.js` applies again. The dialog's connection test calls `GET /health`. The API's CORS config allows only origin `null` (a `file://` page) and only `GET` with the `X-API-Key` header, so serving the dashboard from an HTTP origin needs a CORS change.

Dashboard code: `dashboard/README.md` describes the structure and how to add cards, pages and components. Key constraints:
- **Classic scripts only:** pages opened from `file://` cannot load ES modules. Each JS file defines one global, and `index.html` sets the load order.
- **Chart.js:** `vendor/chart.js/` holds unmodified files from the npm package. `package.json` only pins the version for Dependabot, and `.github/workflows/dashboard-vendor.yml` syncs the files in pull requests that change it. Never edit them by hand, and load nothing from a CDN.
- **Components:** pages are built from light-DOM custom elements (`mq-*`) that take data through `setData()`.
- **Selected app:** `Apps` (`js/core/apps.js`) keeps the app chosen in the topbar's switcher, and `Api.get` appends it as `app_id` automatically.
- **Event Explorer:** `events.html` shows the custom events. Its period limits (`EARLIEST_DAY`, `MAX_PERIOD_DAYS` in `constants.js`) mirror `api/event_queries.py`. Event names, property names and values come from apps, so insert them only as text (`Dom.el`), never as HTML. Property filters (`js/core/property-filter.js`) use the format of the API's `properties` parameter.
- **Where values live:** visual values go in `css/base/tokens.css`. Repeated or configurable values go in `js/core/constants.js`.

## Architecture

**Data flow:** the SDK queues events, then POSTs them as a batch to `/v1/events/batch`. The API stores it in three tables: `users`, `sessions` and `events`. The `/v1/analytics/*` GET endpoints compute aggregates with raw SQL on every request. The dashboard calls those endpoints and renders charts.

**API versioning:** all endpoints except `GET /health` live under `/v1` (the `v1` router in `main.py`). The SDK hardcodes the version in `HTTPEventTransport`, the dashboard in `API_PREFIX` (`constants.js`); the configured base URL never contains it. Only breaking changes need a new version. Shipped apps keep sending to the old one, and the SDK keeps only a limited number of undelivered events, so removing an ingestion version loses events.

**Two auth schemes:**
- **Ingestion (`POST /v1/events/batch`):** HMAC-SHA256 over `timestamp_bytes + raw_body`, keyed with `API_SECRET`, sent in the `X-Timestamp` and `X-Signature` headers. Timestamps older than 300s are rejected. The signature covers the exact raw bytes, so tests serialize with `separators=(',', ':')` to match what `TestClient` sends. The secret never goes over the wire.
- **Reads (`GET /v1/analytics/*`):** a static `X-API-Key` header compared to `API_KEY` (`auth.verify_api_key`).

**Errors (`api/errors.py`):** every error response is `{"code": ..., "detail": ...}`; `code` is the stable identifier, `detail` is a text (a list for `validation_failed`). Raise a `MotiqError` subclass instead of `HTTPException`. All handlers go through `report_error`, which only logs for now and must never receive secrets, signatures or event contents. Constraints:
- **Status codes:** the SDK depends on them. Only 201 counts as delivered, a batch is dropped on 400, 413 and 422, and everything else is retried. So ingestion must keep answering 201, and server-side failures must stay 5xx. The SDK also checks for the code `timestamp_out_of_range`.
- **Signature first:** ingestion parses the body in `get_verified_events`, after the HMAC check. A normal FastAPI body parameter would be parsed before it.
- **Invalid events:** events are validated one by one. Invalid ones are left out and logged as `events_rejected`, and the batch still gets a 201. Only a malformed batch, or one without any valid event, gets a 422.
- **Middleware order:** `register_error_handling` must run before `CORSMiddleware` is added, otherwise the dashboard cannot read 500 responses.
- **Startup:** the server refuses to start without `API_KEY` and `API_SECRET`.

**Database (`api/database.py`):** there are two engines on the same SQLite file, both made by `create_sqlite_engine`. `get_db` is read-write and is used for ingestion. `get_readonly_db` opens the file with the `mode=ro` URI and is meant for analytics GET endpoints. The read-write engine turns on WAL and foreign keys, which SQLite leaves off by default, so open the file for writing only through it. The schema is created in the FastAPI lifespan via `Base.metadata.create_all`. There are no migrations: after a schema change, delete `database.db` (`seed_dev_db.py` and the tests recreate their tables).

**Tables (`api/orm_models.py`):**
- **`users`:** one row per user and app, with `first_seen`.
- **`sessions`:** one row per session with its user, app, times and device columns. `app_launched` and `app_backgrounded` are stored only here, not as events.
- **`events`:** the custom events. `event_id` comes from the SDK and is the primary key. `properties` is a JSON **string**.
- **Deletion:** deleting a user cascades to their sessions and events.

**Ingestion (`crud.create_events`):** every event creates or updates its user and session. All statements are upserts that can be repeated and do not depend on the order, because the SDK sends a batch again if it did not get the response, and `app_launched` can arrive after other events of its session. So `started_at`, `ended_at` and the device columns can be `NULL`. A duplicate must never cause an error: a 5xx would make the SDK send the same batch forever.

**Timestamps:** stored as UTC text with exactly three fractional digits (`timestamps.to_stored_format`) and compared as text, so every stored value and every window bound must use that function. Events more than 5 minutes in the future are rejected, because `last_event_at` would count the user as active until then.

**Analytics (`api/crud.py`):** all queries here read only `users` and `sessions`; the custom events have their own module (see below). They depend on SDK-defined conventions:
- **Breakdowns:** each user counts once, with the latest known value of their sessions. The device columns are filled from the `app_launched` properties of the same name (`crud.DEVICE_COLUMNS`), which the SDK sets in `Motiq+Lifecycle.swift` `recordAppLaunch(context:timestamp:sessionID:)`. Changing a property name requires changing both sides.
- **App versions:** `GET /v1/analytics/app-versions/breakdown` covers only sessions started in the last 30 days. It requires `app_id`, since versions of different apps must not mix; the dashboard shows an empty state while all apps are selected.
- **Session duration:** the time from `app_launched` to `app_backgrounded`, or to the last event if `app_backgrounded` is missing, e.g. after a crash. Sessions without `app_launched` have no duration.
- **Active users and sessions:** a session counts in a period if its `last_event_at` is in it.
- **Users:** `user_id` is the device's IDFV (or `Unknown`), and "users" means distinct `user_id`.
- **Apps:** every event has an `app_id`, by default the bundle ID (`Configuration.appID`). Every `/v1/analytics/*` endpoint except `apps` takes an optional `?app_id=` query parameter, applied in `crud.py` through `_app_filter`. Without it, the analytics cover all apps, and a user of several apps counts once. `GET /v1/analytics/apps` lists the app ids for the dashboard's app switcher.

**Custom events (`api/event_explorer.py`, parameters in `api/event_queries.py`):** three endpoints serve the dashboard's Event Explorer: `GET /v1/analytics/events` (names, counts and the versions to filter by), `/events/details` (totals, timeline, properties, context) and `/events/recent` (single events, paged with `before`).
- **Period:** `start` and `end` are whole days, both included, in the IANA `timezone` of the viewer (default UTC). This differs from the rolling windows of the other endpoints. The timeline has hours for one day, days for up to 45 days and weeks above that. `tzdata` is a dependency because minimal systems have no time zone database.
- **Filters:** `app_version` (requires `app_id`), `os_version`, and `properties`, a JSON object of property name to `{"values": [...]}` or `{"min": ..., "max": ...}` (`max` is excluded). Values of one property are alternatives, different properties all have to match. A filtered property is counted without its own filter, so its other values stay available.
- **Property display:** properties are schemaless, so `display` tells the dashboard how to show one: `values`, `distribution`, `unique` (ids) or `nested`. It depends on all values in the period, not only the matching ones, so it does not change while filtering.
- **Privacy:** no endpoint returns a user id. Keep it that way: single users must not be traceable.
- **SQL:** property names and values come from apps, so they are always bound parameters and read with `json_each`, never put into a JSON path. Stored properties can contain `NaN` and `Infinity`, which a JSON response cannot.

**SDK (`sdk/Sources/Motiq/`):** `Motiq` is a `final class: Sendable` whose mutable state lives in one `OSAllocatedUnfairLock<State>`. The public API is synchronous; `track`, `isEnabled` and `flush` are callable from any thread, `configure` and `setEnabled` are `@MainActor`. Only sending is async. Code inside `state.withLock` must never `await`, do I/O or log. There is exactly one configured instance: `Motiq.configure(_:)` (`@MainActor`) creates it as `Motiq.shared` and ignores further calls; before that, `shared` is a placeholder that drops events. The `init` is internal and exists for injecting fakes in tests. Helpers are separate types: `HTTPEventTransport`/`DebugEventTransport` (behind `EventTransport`), `QueueStore` (persistence), `ConsentStore` (the opt-in choice in `UserDefaults`), `DeviceContext` (UIKit snapshot taken on the main actor), `ConnectivityMonitor` (an `NWPathMonitor` that runs only while tracking is on). `track` drops events named like a `LifecycleEvent`, because they would change the session in the API. Its signature requires properties to be `Encodable`, but encoding can still fail at runtime (e.g. `Double.nan`), so it also drops such properties and logs a warning, because one such value would make encoding the whole batch fail. `PrivacyInfo.xcprivacy` declares the collected data and the `UserDefaults` access; update it when either changes.

Tracking is opt-in and off by default:
- **Without consent:** nothing is recorded, and no device information (IDFV, `DeviceContext`, network path) may be read. Only `launchState` is kept up to date.
- **`setEnabled(true)`:** starts a new session and, in the foreground, records `app_launched` with the current time. Never backdate it to the real launch.
- **`setEnabled(false)`:** clears the queue and sets `State.isPurgePending`; the flush loop then deletes the persisted events, and a batch being sent at that moment is not persisted. `State.consentPeriod` keeps events started before a withdrawal from being recorded after a new opt-in.
- **`configure` without consent:** also purges, in case the app was killed before the deletion ran.

Errors (`MotiqError.swift`): every warning and error is a `MotiqError` with a stable `code` and goes through `Motiq.report(_:context:)`. Messages are logged publicly, so they must never contain secrets, signatures, user ids, property values or response bodies; use `MotiqError.cause(of:)` for system errors. Delivered batches are logged at `notice`, because iOS does not store `info` and `debug` permanently.

How the queue flushes:
- **Triggers:** a flush happens at `batchSize`, after `flushInterval`, on `flush()`, and when the app enters the background (inside a `UIApplication` background task).
- **Flush loop:** one loop runs at a time; it takes events out of the queue when sending, so events tracked meanwhile wait for the next batch. Only the loop touches `QueueStore`.
- **Delivered:** only a 201, because a proxy or captive portal may answer with another 2xx. Redirects are not followed.
- **Dropped:** 400, 413, 422 and batches that cannot be encoded, because the same content would fail again.
- **Kept:** every other failure, including a wrong secret or URL. The batch is persisted to disk; after the next successful send, persisted events are retried in chunks of 100 (or `batchSize`, if larger) and removed from disk only once delivered. `QueueStore` keeps at most 1000 events and drops the oldest.
- **`debugMode`:** `DebugEventTransport` dumps the batch to the console instead of sending it and returns `.notSent`, which leaves persisted events alone.
- **`app_launched` and sessions:** tracked on `willEnterForegroundNotification`, which scene-based apps also receive on the first launch; `didBecomeActive` covers apps without scenes, and `configure` covers a scene that is already active. `State.launchState` prevents duplicates; a new session id starts only when returning from the background. Note that `applicationState` is already `.active` in `App.init`, before any scene exists, so it is not a usable signal. The device snapshot (color scheme and orientation from the active window scene) is taken at that moment; if no network path is known yet, recording waits for it (max 1s).

**Time windows:** analytics never use SQLite's `'now'`. The reference time comes from the `main.get_now` dependency and is passed to `crud`, which computes window bounds in Python in the stored ISO-8601 format, so comparisons are exact to the millisecond.

**Tests (`api/conftest.py`):** these use a session-scoped SQLite file at `api/tests/mock.db`. `tests/seed.py` seeds it once per session; the seed deletes all data first and stores the events through `crud.create_events`. It generates ~19k events for two apps from a fixed random seed, relative to `seed.FIXED_NOW`, and `get_now` is overridden with the same value, so expected numbers do not depend on the time of day. Changing the generator changes those numbers. Both `get_db` and `get_readonly_db` are overridden to use this session. Tests that add data use the `make_event` fixture with `store` or `helpers.post_events`; its user is deleted after the test. `tests/seed.py` is also reused by `seed_dev_db.py` for local dev data, relative to the current time.
