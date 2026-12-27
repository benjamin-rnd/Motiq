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
- **Where values live:** visual values go in `css/base/tokens.css`. Repeated or configurable values go in `js/core/constants.js`.

## Architecture

**Data flow:** the SDK queues events, then POSTs them as a batch to `/v1/events/batch`. The API stores each event as a row in a single `events` table. The `/v1/analytics/*` GET endpoints compute aggregates with raw SQL on every request. The dashboard calls those endpoints and renders charts.

**API versioning:** all endpoints except `GET /health` live under `/v1` (the `v1` router in `main.py`). The SDK hardcodes the version in `HTTPEventTransport`, the dashboard in `API_PREFIX` (`constants.js`); the configured base URL never contains it. Only breaking changes need a new version. Shipped apps keep sending to the old one, and the SDK keeps only a limited number of undelivered events, so removing an ingestion version loses events.

**Two auth schemes:**
- **Ingestion (`POST /v1/events/batch`):** HMAC-SHA256 over `timestamp_bytes + raw_body`, keyed with `API_SECRET`, sent in the `X-Timestamp` and `X-Signature` headers. Timestamps older than 300s are rejected. The signature covers the exact raw bytes, so tests serialize with `separators=(',', ':')` to match what `TestClient` sends. The secret never goes over the wire.
- **Reads (`GET /v1/analytics/*`):** a static `X-API-Key` header compared to `API_KEY` (`auth.verify_api_key`).

**Errors (`api/errors.py`):** every error response is `{"code": ..., "detail": ...}`; `code` is the stable identifier, `detail` is a text (a list for `validation_failed`). Raise a `MotiqError` subclass instead of `HTTPException`. All handlers go through `report_error`, which only logs for now and must never receive secrets, signatures or event contents. Constraints:
- **Status codes:** the SDK depends on them. Only 201 counts as delivered, a batch is dropped on 400, 413 and 422, and everything else is retried. So ingestion must keep answering 201, and server-side failures must stay 5xx. The SDK also checks for the code `timestamp_out_of_range`.
- **Signature first:** ingestion parses the body in `get_verified_batch`, after the HMAC check. A normal FastAPI body parameter would be parsed before it.
- **Middleware order:** `register_error_handling` must run before `CORSMiddleware` is added, otherwise the dashboard cannot read 500 responses.
- **Startup:** the server refuses to start without `API_KEY` and `API_SECRET`.

**Database (`api/database.py`):** there are two engines on the same SQLite file. `get_db` is read-write and is used for ingestion. `get_readonly_db` opens the file with the `mode=ro` URI and is meant for analytics GET endpoints. The schema is created in the FastAPI lifespan via `Base.metadata.create_all`. There are no migrations.

**Event storage:** `properties` is stored as a JSON **string** (`json.dumps` in `crud.create_event`). Queries in `crud.py` use SQLite's `json_extract`/`json_each` and SQLite date functions (`datetime('now', ...)`) on ISO-8601 timestamp strings. Analytics depend on SDK-defined conventions:
- **Breakdowns:** device, OS, color scheme, orientation, connectivity and accessibility come from the `app_launched` event's properties. The SDK sets these in `Motiq+Lifecycle.swift` `trackAppLaunch(context:timestamp:sessionID:)`. Changing a property name requires changing both sides.
- **App versions:** `GET /v1/analytics/app-versions/breakdown` differs from the other breakdowns: each user active in the last 30 days counts once, with the `app_version` of their latest `app_launched`. It requires `app_id`, since versions of different apps must not mix; the dashboard shows an empty state while all apps are selected.
- **Session duration:** computed per `session_id` as the time from `app_launched` to `app_backgrounded`.
- **Users:** `user_id` is the device's IDFV, and "users" means distinct `user_id`.
- **Cross-app mode:** `app_id` is set only when the SDK runs in `.crossApp(appId:)` mode. Every `/v1/analytics/*` endpoint takes an optional `?app_id=` query parameter, applied in `crud.py` through the bound `APP_FILTER` fragment. Without it, the analytics cover all apps, including events with a `NULL` `app_id`. `GET /v1/analytics/apps` lists the distinct non-null app ids for the dashboard's app switcher.

**SDK (`sdk/Sources/Motiq/`):** `Motiq` is a `final class: Sendable` whose mutable state lives in one `OSAllocatedUnfairLock<State>`. The public API is synchronous; `track`, `isEnabled` and `flush` are callable from any thread, `configure` and `setEnabled` are `@MainActor`. Only sending is async. Code inside `state.withLock` must never `await`, do I/O or log. There is exactly one configured instance: `Motiq.configure(_:)` (`@MainActor`) creates it as `Motiq.shared` and ignores further calls; before that, `shared` is a placeholder that drops events. The `init` is internal and exists for injecting fakes in tests. Helpers are separate types: `HTTPEventTransport`/`DebugEventTransport` (behind `EventTransport`), `QueueStore` (persistence), `ConsentStore` (the opt-in choice in `UserDefaults`), `DeviceContext` (UIKit snapshot taken on the main actor), `ConnectivityMonitor` (an `NWPathMonitor` that runs only while tracking is on). `track` drops properties that `JSONEncoder` cannot encode (types that are not `Encodable`, `Double.nan`) and logs a warning, because one such value would make encoding the whole batch fail. `PrivacyInfo.xcprivacy` declares the collected data and the `UserDefaults` access; update it when either changes.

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
- **Kept:** every other failure, including a wrong secret or URL. The batch is persisted to disk; after the next successful send, persisted events are retried in chunks and removed from disk only once delivered. `QueueStore` keeps at most 1000 events and drops the oldest.
- **`debugMode`:** `DebugEventTransport` dumps the batch to the console instead of sending it and returns `.notSent`, which leaves persisted events alone.
- **`app_launched` and sessions:** tracked on `willEnterForegroundNotification`, which scene-based apps also receive on the first launch; `didBecomeActive` covers apps without scenes, and `configure` covers a scene that is already active. `State.launchState` prevents duplicates; a new session id starts only when returning from the background. Note that `applicationState` is already `.active` in `App.init`, before any scene exists, so it is not a usable signal. The device snapshot (color scheme and orientation from the active window scene) is taken at that moment; if no network path is known yet, recording waits for it (max 1s).

**Time windows:** analytics never use SQLite's `'now'`. The reference time comes from the `main.get_now` dependency and is passed to `crud`, which computes window bounds in Python in the stored ISO-8601 format, so comparisons are exact to the second.

**Tests (`api/conftest.py`):** these use a session-scoped SQLite file at `api/tests/mock.db`. `tests/seed.py` seeds it once per session; the seed deletes all events first. It generates ~16k events for two apps from a fixed random seed, relative to `seed.FIXED_NOW`, and `get_now` is overridden with the same value, so expected numbers do not depend on the time of day. Changing the generator changes those numbers. Both `get_db` and `get_readonly_db` are overridden to use this session. `tests/seed.py` is also reused by `seed_dev_db.py` for local dev data, relative to the current time.
