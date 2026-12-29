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
/// Tracking is off until you turn it on with ``setEnabled(_:)``, typically after the user agreed to it.
///
/// ## Quick Start
/// ```swift
/// // In your @main App's init
/// Motiq.configure(.init(
///     baseURL: URL(string: "https://analytics.example.com")!,
///     apiSecret: "your-api-secret"
/// ))
///
/// // Once the user agrees, e.g. during onboarding
/// Motiq.shared.setEnabled(true)
///
/// // Anywhere
/// Motiq.shared.track("button_tapped", properties: ["screen": "home"])
/// ```
public final class Motiq: Sendable {

    static let logger = Logger(subsystem: "Motiq", category: "Motiq")

    let configuration: Configuration?
    let transport: any EventTransport
    let store: QueueStore
    let consentStore: ConsentStore
    let makeDeviceContext: @MainActor @Sendable () -> DeviceContext
    let connectivity: ConnectivityMonitor
    let state: OSAllocatedUnfairLock<State>
    let lifecycleObservers = OSAllocatedUnfairLock<[any NSObjectProtocol]>(uncheckedState: [])

    struct State: Sendable {
        var isEnabled = false
        var consentPeriod = 0
        var sessionID = UUID().uuidString
        var deviceContext = DeviceContext.unknown
        var queue: [Event] = []
        var flushTimer: Task<Void, Never>?
        var flushTask: Task<Void, Never>?
        var isFlushRequested = false
        var isPurgePending = false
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
    /// Events tracked before this call are dropped, and nothing is recorded until tracking is turned
    /// on with ``setEnabled(_:)``. That choice is remembered across launches.
    ///
    /// Further calls are ignored with a warning, so there is never more than one instance tracking
    /// app lifecycle events.
    ///
    /// ## Example
    /// ```swift
    /// Motiq.configure(.init(
    ///     baseURL: URL(string: "https://analytics.example.com")!,
    ///     apiSecret: "your-api-secret",
    ///     batchSize: 20,
    ///     flushInterval: .seconds(60),
    ///     debugMode: false
    /// ))
    /// ```
    @MainActor
    public static func configure(_ configuration: Configuration) {
        guard configuredShared.withLock({ $0 }) == nil else {
            report(.alreadyConfigured)
            return
        }

        let transport: any EventTransport = configuration.debugMode
            ? DebugEventTransport()
            : HTTPEventTransport(configuration: configuration)

        let motiq = Motiq(
            configuration: configuration,
            transport: transport,
            store: QueueStore(),
            consentStore: ConsentStore(),
            makeDeviceContext: { .current() }
        )
        configuredShared.withLock { $0 = motiq }
    }

    // MARK: Initialization

    @MainActor
    init(
        configuration: Configuration,
        transport: any EventTransport,
        store: QueueStore,
        consentStore: ConsentStore,
        makeDeviceContext: @escaping @MainActor @Sendable () -> DeviceContext
    ) {
        self.configuration = configuration
        self.transport = transport
        self.store = store
        self.consentStore = consentStore
        self.makeDeviceContext = makeDeviceContext
        self.connectivity = ConnectivityMonitor()
        self.state = OSAllocatedUnfairLock(initialState: State())

        if consentStore.load() {
            startCollecting()
        } else {
            Self.logger.notice("Tracking is off. No events are recorded until setEnabled(true) is called.")
            discardUnsentEvents()
        }
        observeAppLifecycle()
        trackAppLaunchIfAlreadyActive()
    }

    private init() {
        self.configuration = nil
        self.transport = DebugEventTransport()
        self.store = QueueStore()
        self.consentStore = ConsentStore()
        self.makeDeviceContext = { .unknown }
        self.connectivity = ConnectivityMonitor()
        self.state = OSAllocatedUnfairLock(initialState: State())
    }

    deinit {
        state.withLock { $0.flushTimer?.cancel() }
        lifecycleObservers.withLockUnchecked { observers in
            observers.forEach { NotificationCenter.default.removeObserver($0) }
        }
    }

    // MARK: Public API

    /// Whether tracking is on. `false` until ``setEnabled(_:)`` turns it on.
    ///
    /// Always `false` before ``configure(_:)`` is called.
    public var isEnabled: Bool {
        state.withLock { $0.isEnabled }
    }

    /// Turns tracking on or off, e.g. when the user agrees to it or withdraws their consent.
    ///
    /// Tracking is off by default. The choice is stored in `UserDefaults` and applies to later
    /// launches too, so call this only when the user makes or changes their choice. Setting the
    /// current value again has no effect. Call ``configure(_:)`` first; before that, this does nothing.
    ///
    /// - **Turning on** starts a new session. If the app is in the foreground, `app_launched` is
    ///   recorded with the current time. Nothing from before is recorded retroactively.
    /// - **Turning off** applies immediately: later events are dropped, and events that were not
    ///   sent yet are deleted. A request that is already running may still reach your backend, and
    ///   events your backend already received are not deleted.
    ///
    /// While tracking is off, Motiq does not read any device information.
    ///
    /// ## Example
    /// ```swift
    /// Button("Allow") { Motiq.shared.setEnabled(true) }
    /// Button("Don't allow") { Motiq.shared.setEnabled(false) }
    /// ```
    @MainActor
    public func setEnabled(_ enabled: Bool) {
        guard configuration != nil else {
            Self.warnUnconfigured()
            return
        }
        guard enabled != isEnabled else { return }

        consentStore.save(enabled)
        if enabled {
            startCollecting()
            trackAppLaunchAfterEnabling()
        } else {
            stopCollecting()
        }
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
    ///     Values can be strings, numbers, booleans, `Date`, `URL`, `UUID`, your own `Encodable`
    ///     types, and arrays or dictionaries with a single value type. For nested data with mixed
    ///     types, define an `Encodable` struct. A value that fails to encode as JSON, such as
    ///     `Double.nan`, is left out with a warning; the event itself is still recorded.
    ///
    /// - Note: Has no effect until tracking is turned on with ``setEnabled(_:)``. The names
    ///   `app_launched` and `app_backgrounded` are reserved for the events Motiq records by itself;
    ///   events with these names are dropped with a warning.
    ///
    /// ## Example
    /// ```swift
    /// Motiq.shared.track("button_tapped", properties: ["screen": "home", "variant": "A"])
    /// ```
    public func track(_ name: String, properties: [String: any Encodable & Sendable] = [:]) {
        guard LifecycleEvent(rawValue: name) == nil else {
            Self.report(.reservedEventName(name))
            return
        }
        record(name, properties: properties)
    }

    /// Sends all queued events now instead of waiting for the batch size or flush interval.
    public func flush() {
        startFlush()
    }

    // MARK: Consent

    @MainActor
    private func startCollecting() {
        connectivity.start()
        let context = makeDeviceContext()
        state.withLock { state in
            state.deviceContext = context
            state.sessionID = UUID().uuidString
            state.isEnabled = true
        }
    }

    @MainActor
    private func stopCollecting() {
        state.withLock { state in
            state.isEnabled = false
            state.consentPeriod += 1
            state.deviceContext = .unknown
        }
        connectivity.stop()
        discardUnsentEvents()
    }

    private func discardUnsentEvents() {
        state.withLock { state in
            state.queue.removeAll()
            state.isPurgePending = true
        }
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
        properties: [String: any Encodable & Sendable],
        timestamp: Date = Date(),
        sessionID fixedSessionID: String? = nil
    ) {
        guard let configuration else {
            Self.warnUnconfigured()
            return
        }

        let snapshot = state.withLock { state in
            state.isEnabled ? (state.deviceContext.userID, state.sessionID, state.consentPeriod) : nil
        }
        guard let (userID, currentSessionID, consentPeriod) = snapshot else {
            Self.logDropped(name)
            return
        }

        let codableProperties = Self.encodableProperties(properties, eventName: name)
        let batchSize = configuration.effectiveBatchSize

        let event = Event(
            id: UUID().uuidString,
            name: name,
            userID: userID,
            sessionID: fixedSessionID ?? currentSessionID,
            appID: configuration.appID,
            timestamp: timestamp.formatted(Event.timestampFormat),
            properties: codableProperties
        )

        let result: RecordResult = state.withLock { state in
            guard state.isEnabled, state.consentPeriod == consentPeriod else { return .disabled }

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
            Self.logDropped(name)
        }
    }

    private static func logDropped(_ name: String) {
        logger.debug("Tracking is off, dropped event \(name, privacy: .public)")
    }

    private static func encodableProperties(
        _ properties: [String: any Encodable & Sendable],
        eventName: String
    ) -> [String: AnyCodable] {
        let candidates = properties.mapValues { AnyCodable($0) }
        let encoder = JSONEncoder()
        guard (try? encoder.encode(candidates)) == nil else { return candidates }

        return candidates.filter { key, value in
            guard (try? encoder.encode([value])) == nil else { return true }
            report(.propertyNotEncodable(property: key, event: eventName))
            return false
        }
    }

    private static func warnUnconfigured() {
        let shouldWarn = didWarnUnconfigured.withLock { didWarn in
            defer { didWarn = true }
            return !didWarn
        }
        if shouldWarn {
            report(.notConfigured)
        }
    }

}
