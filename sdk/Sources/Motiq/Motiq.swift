//
//  Motiq.swift
//  Motiq
//

import AnyCodable
import Foundation
import os

/// The Motiq analytics SDK for iOS.
///
/// Configure Motiq once at app launch, then track events anywhere in your app.
/// All methods are synchronous and can be called from any thread.
///
/// ## Quick Start
/// ```swift
/// // In your @main App's init
/// Motiq.configure(.init(
///     baseURL: URL(string: "https://analytics.example.com")!,
///     apiSecret: "your-api-secret"
/// ))
///
/// // Anywhere
/// Motiq.shared.track("button_tapped", properties: ["screen": "home"])
/// ```
public final class Motiq: Sendable {

    static let logger = Logger(subsystem: "Motiq", category: "Motiq")

    let configuration: Configuration?
    let transport: any EventTransport
    let store: QueueStore
    let connectivity: ConnectivityMonitor
    let state: OSAllocatedUnfairLock<State>
    let lifecycleObservers = OSAllocatedUnfairLock<[any NSObjectProtocol]>(uncheckedState: [])

    struct State: Sendable {
        var isEnabled = true
        var sessionID = UUID().uuidString
        var deviceContext: DeviceContext
        var queue: [Event] = []
        var flushTimer: Task<Void, Never>?
        var flushTask: Task<Void, Never>?
        var isFlushRequested = false
        var launchState: LaunchState = .awaitingFirstLaunch
    }

    enum LaunchState: Sendable {
        case awaitingFirstLaunch
        case inForeground
        case inBackground
    }

    // MARK: Shared instance

    private static let configuredShared = OSAllocatedUnfairLock<Motiq?>(initialState: nil)
    private static let unconfiguredShared = Motiq()
    private static let didWarnUnconfigured = OSAllocatedUnfairLock(initialState: false)

    /// The single Motiq instance, created by ``configure(_:)``.
    ///
    /// Before ``configure(_:)`` is called, this returns a placeholder that drops all events
    /// and logs a warning once.
    public static var shared: Motiq {
        configuredShared.withLock { $0 } ?? unconfiguredShared
    }

    /// Configures Motiq and creates the ``shared`` instance.
    ///
    /// Call this once at app launch, e.g. in your `@main` App's `init`, before tracking any events.
    /// Events tracked before this call are dropped. Further calls are ignored with a warning, so
    /// there is never more than one instance tracking app lifecycle events.
    ///
    /// ## Example
    /// ```swift
    /// Motiq.configure(.init(
    ///     baseURL: URL(string: "https://analytics.example.com")!,
    ///     apiSecret: "your-api-secret",
    ///     trackingMode: .crossApp(appId: "com.example.MyApp"),
    ///     batchSize: 20,
    ///     flushInterval: .seconds(60),
    ///     debugMode: false
    /// ))
    /// ```
    @MainActor
    public static func configure(_ configuration: Configuration) {
        guard configuredShared.withLock({ $0 }) == nil else {
            logger.warning("Motiq.configure(_:) was called more than once; the call is ignored.")
            return
        }

        let transport: any EventTransport = configuration.debugMode
            ? DebugEventTransport()
            : HTTPEventTransport(configuration: configuration)

        let motiq = Motiq(
            configuration: configuration,
            transport: transport,
            store: QueueStore(),
            deviceContext: .current()
        )
        configuredShared.withLock { $0 = motiq }
    }

    // MARK: Initialization

    @MainActor
    init(configuration: Configuration, transport: any EventTransport, store: QueueStore, deviceContext: DeviceContext) {
        self.configuration = configuration
        self.transport = transport
        self.store = store
        self.connectivity = ConnectivityMonitor()
        self.state = OSAllocatedUnfairLock(initialState: State(deviceContext: deviceContext))

        connectivity.start()
        observeAppLifecycle()
        trackAppLaunchIfAlreadyActive()
    }

    private init() {
        self.configuration = nil
        self.transport = DebugEventTransport()
        self.store = QueueStore()
        self.connectivity = ConnectivityMonitor()
        self.state = OSAllocatedUnfairLock(initialState: State(deviceContext: .unknown))
    }

    deinit {
        state.withLock { $0.flushTimer?.cancel() }
        lifecycleObservers.withLockUnchecked { observers in
            observers.forEach { NotificationCenter.default.removeObserver($0) }
        }
    }

    // MARK: Public API

    /// Whether events are currently recorded. Defaults to `true`.
    public var isEnabled: Bool {
        state.withLock { $0.isEnabled }
    }

    /// Pauses or resumes tracking.
    ///
    /// While disabled, ``track(_:properties:)`` drops every event, including the automatic
    /// `app_launched` and `app_backgrounded` events. Events queued before disabling are still sent.
    /// The change applies immediately: an event tracked after `setEnabled(false)` returns is
    /// always dropped.
    ///
    /// ## Example
    /// ```swift
    /// Motiq.shared.setEnabled(false)
    /// ```
    public func setEnabled(_ enabled: Bool) {
        state.withLock { $0.isEnabled = enabled }
    }

    /// Tracks a named event with optional custom properties.
    ///
    /// The event is queued synchronously and sent automatically, either when the batch size
    /// is reached or when the flush interval expires.
    ///
    /// - Parameters:
    ///   - name: The name of the event (e.g. `"button_tapped"`, `"purchase_completed"`).
    ///     Past-tense names are recommended for consistency.
    ///   - properties: Additional metadata to attach to the event. Defaults to `[:]`.
    ///     Values must be encodable as JSON: strings, numbers, booleans, `Date`, `URL`, `UUID`,
    ///     your own `Encodable` types, and arrays or dictionaries of these. Any other value,
    ///     including `Double.nan`, is left out with a warning; the event itself is still recorded.
    ///
    /// - Note: Has no effect while Motiq is disabled via ``setEnabled(_:)``.
    ///
    /// ## Example
    /// ```swift
    /// Motiq.shared.track("button_tapped", properties: ["screen": "home", "variant": "A"])
    /// ```
    public func track(_ name: String, properties: [String: any Sendable] = [:]) {
        record(name, properties: properties)
    }

    /// Sends all queued events now instead of waiting for the batch size or flush interval.
    public func flush() {
        startFlush()
    }

    // MARK: Recording

    private enum RecordResult: Sendable {
        case queued
        case batchFull
        case disabled
    }

    func record(
        _ name: String,
        properties: [String: any Sendable],
        timestamp: Date = Date(),
        sessionID fixedSessionID: String? = nil
    ) {
        guard let configuration else {
            Self.warnUnconfigured()
            return
        }

        let codableProperties = Self.encodableProperties(properties, eventName: name)
        let timestampString = timestamp.ISO8601Format()
        let appID = configuration.trackingMode.appID
        let batchSize = configuration.effectiveBatchSize

        let (userID, currentSessionID) = state.withLock { ($0.deviceContext.userID, $0.sessionID) }
        let event = Event(
            name: name,
            userID: userID,
            sessionID: fixedSessionID ?? currentSessionID,
            appID: appID,
            timestamp: timestampString,
            properties: codableProperties
        )

        let result: RecordResult = state.withLock { state in
            guard state.isEnabled else { return .disabled }

            state.queue.append(event)

            if state.queue.count >= batchSize {
                return .batchFull
            }
            if state.flushTimer == nil, state.flushTask == nil {
                state.flushTimer = makeFlushTimer()
            }
            return .queued
        }

        switch result {
        case .queued:
            break
        case .batchFull:
            startFlush()
        case .disabled:
            Self.logger.debug("Motiq is disabled, dropped event \(name, privacy: .public)")
        }
    }

    private static func encodableProperties(
        _ properties: [String: any Sendable],
        eventName: String
    ) -> [String: AnyCodable] {
        let candidates = properties.mapValues { AnyCodable($0) }
        let encoder = JSONEncoder()
        guard (try? encoder.encode(candidates)) == nil else { return candidates }

        return candidates.filter { key, value in
            guard (try? encoder.encode([value])) == nil else { return true }
            logger.warning(
                "Dropped property \(key, privacy: .public) of event \(eventName, privacy: .public): not encodable as JSON"
            )
            return false
        }
    }

    private static func warnUnconfigured() {
        let shouldWarn = didWarnUnconfigured.withLock { didWarn in
            defer { didWarn = true }
            return !didWarn
        }
        if shouldWarn {
            logger.warning("Motiq.shared was used before Motiq.configure(_:); events are dropped.")
        }
    }

}
