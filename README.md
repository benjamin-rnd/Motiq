# Motiq

Motiq is a self-hosted and privacy-friendly analytics SDK for iOS. Its main goal is to help you, as an app developer, better understand your users and figure out how they use your app. Tracking is off by default: Motiq collects nothing until the user agrees and all data stays on your own server.


## Features

- Customize event names and additional information you'd like to collect
- Offline queuing
- Automatic tracking of the user's sessions
- Track several apps with a single server instance (works only if the apps are from the same developer)
- Opt-in tracking: nothing is recorded, stored or sent without the user's consent


## Installation

Motiq consists of three components:

| Component | Folder | Purpose |
|---|---|---|
| API | `api/` | Self-hosted server that receives and stores the events |
| Dashboard | `dashboard/` | Static web page that shows the analytics |
| SDK | `sdk/` | Swift package that you add to your iOS app |

Set them up in this order, since the dashboard and the SDK both need the URL and credentials of the API. To look around without an app, set up the API and the dashboard and fill the database with [sample data](#sample-data).

### 1. API
The API is a FastAPI application with a SQLite database.

**Requirements:** [uv](https://docs.astral.sh/uv/getting-started/installation/)

1. Clone the repository and install the dependencies:
   ```bash
   git clone https://github.com/benjamin-rnd/Motiq
   cd Motiq/api
   uv sync
   ```
2. Create the `.env` file in the repository root:
   ```bash
   cp ../.env.example ../.env
   ```
   Then replace the placeholders in it. The server does not start if one of the values is missing.
   | Variable | Used for | Also needed in |
   |---|---|---|
   | `API_KEY` | Reading the analytics | Dashboard (`apiKey`) |
   | `API_SECRET` | Signing the events the SDK sends | SDK (`apiSecret`) |

   Use a different random value for each, for example from `openssl rand -hex 32`. The file is ignored by Git. Restart the server after changing it.

3. Start the server from the `api/` directory. It creates the database `api/database.db` on the first start.
   ```bash
   uv run uvicorn main:app --host 127.0.0.1 --port 8000
   ```
4. Check that it works:
   ```bash
   curl -H "X-API-Key: <your-api-key>" http://127.0.0.1:8000/health
   ```
   The response contains `"status":"ok"`.

> [!TIP]
> In production, I recommend running uvicorn as a `systemd` service behind a reverse proxy like Caddy or nginx.

### 2. Dashboard
The dashboard needs no installation or web server:

1. Open `dashboard/index.html` in your browser, directly from disk.
2. Click the gear icon and enter the base URL of your API (e.g. `http://127.0.0.1:8000`, without `/v1`) and your `API_KEY`.
3. Click **Test connection**, then **Save**.

> [!NOTE]
> **Event Explorer shows "API not reachable", but the Overview works?** This is probably your ad blocker. Common filter lists such as EasyPrivacy block URLs that contain `/analytics/event`. Some ad blockers, e.g. uBlock Origin Lite in Safari, cannot make an exception for a page opened from disk. In that case, turn off the EasyPrivacy list in the ad blocker's settings, or open the dashboard in a browser or browser profile without an ad blocker.

#### Optional: `config.js`
The settings are stored in your browser. To keep the connection in a file instead, for example to use it in several browsers, create `config.js` from the repository root:

```bash
cp dashboard/config.js.example dashboard/config.js
```

```js
const CONFIG = {
    apiKey: "your-api-key",             // API_KEY from .env
    baseUrl: "http://127.0.0.1:8000"    // without /v1
};
```

Reload the page to apply changes. Values saved in the settings dialog take precedence over `config.js`; to return to the file's values, click **Reset to defaults** and then **Save** (this also resets the other settings). The file is ignored by Git because it contains your API key.

### 3. SDK
**Requirements:** iOS 16+ and Swift 6.3+

1. In Xcode, go to **File** -> **Add Package Dependencies**
2. Enter the repository URL `https://github.com/benjamin-rnd/Motiq`
3. Select **Branch** as the dependency rule, enter `main` and click **Add Package**. There are no versioned releases yet.
4. Configure the SDK in your `App` entry point:

```swift
import Motiq

@main
struct MyApp: App {
  init() {
    Motiq.configure(.init(
      baseURL: URL(string: "https://api.your-server.com")!, // without /v1
      apiSecret: "your-api-secret"                          // API_SECRET from .env
    ))
  }

  var body: some Scene {
    WindowGroup {
      ContentView()
    }
  }
}
```

Tracking is off until you turn it on, see [Ask for consent](#ask-for-consent).

These parameters are optional:

| Parameter | Default | Description |
|---|---|---|
| `appID` | Bundle ID | Identifies the app on your server. If several apps use the same server, the dashboard can filter by app. |
| `batchSize` | `10` | Number of queued events that triggers sending |
| `flushInterval` | `.seconds(60)` | How long queued events wait at most before they are sent |
| `debugMode` | `false` | Prints events to the console instead of sending them |

To test against a local server, use `http://127.0.0.1:8000` as the `baseURL` in the iOS Simulator. If iOS blocks the plain HTTP connection, enable `NSAllowsLocalNetworking` under `NSAppTransportSecurity` in your app's `Info.plist`.

### Sample data
To try out the dashboard without a connected app, fill the database with generated events. From the `api/` directory, run:

```bash
uv run python seed_dev_db.py
```

> [!WARNING]
> The script deletes **all** data in `api/database.db` before it adds the sample data. Never run it on a server with real data.

Press Enter to confirm or Ctrl+C to cancel. The script generates about 45 days of events up to the current time for two apps, `com.example.app` and `com.example.other`. Run it again when the data gets too old for the dashboard's time periods.


## Usage

### Ask for consent
Motiq records nothing until you call `setEnabled(true)`. Let the user decide e.g. during the onboarding:

```swift
struct TrackingConsentView: View {
  let onFinish: () -> Void

  var body: some View {
    VStack {
      Text("Help us improve the app by sharing usage data?")
      Button("Allow") { finish(allowed: true) }
      Button("Don't allow") { finish(allowed: false) }
    }
  }

  private func finish(allowed: Bool) {
    Motiq.shared.setEnabled(allowed)
    onFinish()
  }
}
```

The SDK remembers the choice in `UserDefaults`, so call `setEnabled(_:)` only when the user makes or changes it, not on every launch.

- **Before consent:** no events are recorded, stored or sent, and no device information is read.
- **After consent:** a new session starts with an `app_launched` event at the time of consent. Nothing from before is recorded retroactively.
- **After withdrawal:** tracking stops immediately and events that were not sent yet are deleted. A request that is already running may still arrive, and events already on your server are not deleted.

Also offer a switch in your app's settings, so users can change their mind. `Motiq.shared.isEnabled` returns the current state. It is `false` both for users who declined and for users who were never asked.

> [!NOTE]
> Analytics cover only users who agreed, so user counts are lower than your actual number of users.

### Track events
Once tracking is on, you can track custom events anywhere in your app:

```swift
Motiq.shared.track("button_tapped", properties: ["button": "sign_up"])
```

`track` and `flush` are synchronous and can be called from any thread, so no `Task` or `await` is needed. `configure` and `setEnabled` must be called on the main actor, for example from a SwiftUI view. Event names and properties are fully customizable - use any name and key-value pairs that make sense for your app. Only `app_launched` and `app_backgrounded` are reserved: Motiq records them by itself, and `track` drops events with these names. Events are queued locally and sent to your server in batches, so they are not lost if the user is offline.

> [!IMPORTANT]
> Motiq is meant for usage statistics that help you improve your app, not for collecting personal data. It does not check the content of your events, so you as the developer are responsible for the data you collect. Track only what you need for your statistics and avoid data that identifies a person, such as names or email addresses.
>
> The SDK's privacy manifest covers only the data Motiq collects by itself. If your events contain other kinds of data, such as purchases, declare them in your app's own privacy manifest and in the App Store privacy details.


## Development

After cloning, run `config/setup.sh` once. It installs the API's dependencies and sets up a Git hook that runs the API tests before a push that changes `api/`.

- **API tests:** `uv run pytest` from `api/` (needs the `.env` file). They use their own mock database, so your data stays untouched.
- **SDK tests:** open the repo in Xcode, select an iOS Simulator as the run destination and press **Cmd+U**. Or run this from the repository root:
  ```bash
  xcodebuild test -scheme Motiq -destination 'platform=iOS Simulator,name=iPhone 17'
  ```
- **Dashboard:** see [`dashboard/README.md`](dashboard/README.md) for its structure and how to extend it


## Contributing

This project is currently in early development. If you find a bug or have a feature request, feel free to open an issue 😃
    
