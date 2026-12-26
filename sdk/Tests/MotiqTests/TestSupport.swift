//
//  TestSupport.swift
//  MotiqTests
//

import AnyCodable
import Foundation
import os
@testable import Motiq

final class FakeTransport: EventTransport {

    private struct State {
        var outcomes: [DeliveryOutcome]
        var batches: [[Event]] = []
        var activeSends = 0
        var maxConcurrentSends = 0
    }

    private let state: OSAllocatedUnfairLock<State>
    private let gate: Gate?

    init(outcomes: [DeliveryOutcome] = [], gate: Gate? = nil) {
        self.state = OSAllocatedUnfairLock(initialState: State(outcomes: outcomes))
        self.gate = gate
    }

    var batches: [[Event]] {
        state.withLock { $0.batches }
    }

    var batchNames: [[String]] {
        batches.map { $0.map(\.name) }
    }

    var maxConcurrentSends: Int {
        state.withLock { $0.maxConcurrentSends }
    }

    func send(_ events: [Event]) async -> DeliveryOutcome {
        let outcome = state.withLock { state in
            state.batches.append(events)
            state.activeSends += 1
            state.maxConcurrentSends = max(state.maxConcurrentSends, state.activeSends)
            return state.outcomes.isEmpty ? .delivered : state.outcomes.removeFirst()
        }
        await gate?.wait()
        state.withLock { $0.activeSends -= 1 }
        return outcome
    }

    func waitForBatches(_ count: Int, timeout: Duration = .seconds(10)) async {
        let clock = ContinuousClock()
        let deadline = clock.now + timeout
        while batches.count < count, clock.now < deadline {
            try? await Task.sleep(for: .milliseconds(5))
        }
    }

}

actor Gate {

    private var isOpen = false
    private var waiters: [CheckedContinuation<Void, Never>] = []

    func wait() async {
        guard !isOpen else { return }
        await withCheckedContinuation { waiters.append($0) }
    }

    func open() {
        isOpen = true
        waiters.forEach { $0.resume() }
        waiters.removeAll()
    }

}

final class TemporaryStore: Sendable {

    let store: QueueStore
    private let directory: URL

    init() {
        directory = FileManager.default.temporaryDirectory.appending(path: "MotiqTests-\(UUID().uuidString)")
        store = QueueStore(fileURL: directory.appending(path: "queue.json"))
    }

    deinit {
        try? FileManager.default.removeItem(at: directory)
    }

    var fileExists: Bool {
        FileManager.default.fileExists(atPath: store.fileURL.path(percentEncoded: false))
    }

    var names: [String] {
        store.load().map(\.name)
    }

}

final class TemporaryConsent: Sendable {

    let store: ConsentStore
    private let suiteName: String

    init(isEnabled: Bool? = nil) {
        suiteName = "MotiqTests-\(UUID().uuidString)"
        store = ConsentStore(defaults: UserDefaults(suiteName: suiteName)!)
        if let isEnabled {
            store.save(isEnabled)
        }
    }

    deinit {
        store.defaults.removePersistentDomain(forName: suiteName)
    }

}

extension Event {

    static func stub(
        _ name: String = "event",
        appID: String? = nil,
        properties: [String: AnyCodable] = [:]
    ) -> Event {
        Event(
            name: name,
            userID: "user-1",
            sessionID: "session-1",
            appID: appID,
            timestamp: "2026-01-02T03:04:05Z",
            properties: properties
        )
    }

}

extension DeviceContext {

    static let stub = DeviceContext(
        userID: "user-1",
        deviceModel: "iPhone",
        osVersion: "26.0",
        appVersion: "1.0",
        colorScheme: "light",
        orientation: "portrait",
        accessibilityFeatures: []
    )

}

extension Motiq {

    @MainActor
    static func make(
        transport: any EventTransport,
        store: QueueStore,
        consent: TemporaryConsent = TemporaryConsent(isEnabled: true),
        makeDeviceContext: @escaping @MainActor @Sendable () -> DeviceContext = { .stub },
        trackingMode: TrackingMode = .singleApp,
        batchSize: Int = 100,
        flushInterval: Duration = .seconds(3600)
    ) -> Motiq {
        Motiq(
            configuration: Configuration(
                baseURL: URL(string: "https://analytics.example.com")!,
                apiSecret: "secret",
                trackingMode: trackingMode,
                batchSize: batchSize,
                flushInterval: flushInterval
            ),
            transport: transport,
            store: store,
            consentStore: consent.store,
            makeDeviceContext: makeDeviceContext
        )
    }

    var queuedNames: [String] {
        state.withLock { $0.queue.map(\.name) }
    }

    func waitForQueuedEvents(_ count: Int, timeout: Duration = .seconds(10)) async {
        let clock = ContinuousClock()
        let deadline = clock.now + timeout
        while queuedNames.count < count, clock.now < deadline {
            try? await Task.sleep(for: .milliseconds(5))
        }
    }

    var hasFlushTimer: Bool {
        state.withLock { $0.flushTimer != nil }
    }

    var isFlushing: Bool {
        state.withLock { $0.flushTask != nil }
    }

}
