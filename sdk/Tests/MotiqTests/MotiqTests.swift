//
//  MotiqTests.swift
//  MotiqTests
//

import Foundation
import Testing
@testable import Motiq

@MainActor
struct MotiqTests {

    private let temporary = TemporaryStore()
    private let transport = FakeTransport()

    private func queuedEvents(of motiq: Motiq) -> [Event] {
        motiq.state.withLock { $0.queue }
    }

    // MARK: Event content

    @Test
    func trackQueuesACompleteEvent() throws {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        let sessionID = motiq.state.withLock { $0.sessionID }
        let before = Date()

        // Act
        motiq.track("tapped", properties: ["screen": "home", "count": 3])

        // Assert
        let events = queuedEvents(of: motiq)
        let event = try #require(events.first)
        let timestamp = try Date(event.timestamp, strategy: .iso8601)
        #expect(events.count == 1)
        #expect(event.name == "tapped")
        #expect(event.userID == "user-1")
        #expect(event.sessionID == sessionID)
        #expect(event.appID == nil)
        #expect(event.properties == ["screen": "home", "count": 3])
        #expect(timestamp > before.addingTimeInterval(-1))
        #expect(timestamp <= Date())
    }

    @Test
    func recordUsesTheGivenTimestampAndSession() throws {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)

        // Act
        motiq.record("event", properties: [:], timestamp: Date(timeIntervalSince1970: 0), sessionID: "fixed")

        // Assert
        let event = try #require(queuedEvents(of: motiq).first)
        #expect(event.timestamp == "1970-01-01T00:00:00Z")
        #expect(event.sessionID == "fixed")
    }

    @Test
    func crossAppModeAddsTheAppID() {
        // Arrange
        let motiq = Motiq.make(
            transport: transport,
            store: temporary.store,
            trackingMode: .crossApp(appId: "com.example.app")
        )

        // Act
        motiq.track("event")

        // Assert
        #expect(queuedEvents(of: motiq).map(\.appID) == ["com.example.app"])
    }

    @Test
    func eventsShareTheSessionID() {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)

        // Act
        motiq.track("a")
        motiq.track("b")

        // Assert
        let events = queuedEvents(of: motiq)
        #expect(events.count == 2)
        #expect(Set(events.map(\.sessionID)).count == 1)
    }

    // MARK: Property validation

    private struct Product: Sendable {
        let id: Int
    }

    private struct Plan: Codable, Equatable, Sendable {
        let name: String
        let seats: Int
    }

    @Test(arguments: [Product(id: 1), Double.nan, Double.infinity, [1.0, Double.nan]] as [any Sendable])
    func trackDropsOnlyPropertiesThatAreNotEncodable(value: any Sendable) {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)

        // Act
        motiq.track("purchase", properties: ["invalid": value, "screen": "home"])

        // Assert
        #expect(motiq.queuedNames == ["purchase"])
        #expect(queuedEvents(of: motiq).first?.properties == ["screen": "home"])
    }

    @Test
    func trackKeepsEncodableProperties() {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        let properties: [String: any Sendable] = [
            "string": "text",
            "int": 42,
            "double": 1.5,
            "bool": true,
            "list": ["a", "b"],
            "nested": ["count": 3],
            "date": Date(),
            "url": URL(string: "https://example.com")!,
            "uuid": UUID()
        ]

        // Act
        motiq.track("event", properties: properties)

        // Assert
        #expect(queuedEvents(of: motiq).first?.properties.keys.sorted() == properties.keys.sorted())
    }

    @Test
    func trackSupportsCustomEncodableTypes() throws {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)

        // Act
        motiq.track("purchase", properties: ["plan": Plan(name: "pro", seats: 3)])

        // Assert
        let event = try #require(queuedEvents(of: motiq).first)
        let decoded = try JSONDecoder().decode([String: Plan].self, from: JSONEncoder().encode(event.properties))
        #expect(decoded == ["plan": Plan(name: "pro", seats: 3)])
    }

    @Test
    func invalidPropertyDoesNotBreakTheBatch() throws {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("valid")
        motiq.track("purchase", properties: ["product": Product(id: 1)])
        let batch = EventBatch(events: queuedEvents(of: motiq))

        // Act
        let data = try JSONEncoder().encode(batch)

        // Assert
        let decoded = try JSONDecoder().decode(EventBatch.self, from: data)
        #expect(decoded.events.map(\.name) == ["valid", "purchase"])
    }

    // MARK: Enabling and disabling

    @Test
    func isEnabledByDefault() {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)

        // Act
        let isEnabled = motiq.isEnabled

        // Assert
        #expect(isEnabled)
    }

    @Test
    func dropsEventsWhileDisabled() {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("before")

        // Act
        motiq.setEnabled(false)
        motiq.track("disabled")

        // Assert
        #expect(!motiq.isEnabled)
        #expect(motiq.queuedNames == ["before"])
    }

    @Test
    func recordsEventsAfterEnablingAgain() {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.setEnabled(false)

        // Act
        motiq.setEnabled(true)
        motiq.track("after")

        // Assert
        #expect(motiq.isEnabled)
        #expect(motiq.queuedNames == ["after"])
    }

    @Test
    func sendsEventsQueuedBeforeDisabling() async {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("before")
        motiq.setEnabled(false)

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [["before"]])
    }

    // MARK: Shared instance

    @Test
    func sharedDropsEventsBeforeConfigure() {
        // Arrange
        let motiq = Motiq.shared

        // Act
        motiq.track("dropped")
        motiq.flush()

        // Assert
        #expect(motiq.configuration == nil)
        #expect(motiq.queuedNames.isEmpty)
        #expect(!motiq.isFlushing)
    }

    // MARK: Concurrency

    @Test
    func deliversEveryEventOnceWhenTrackedConcurrently() async {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store, batchSize: 7)
        let expected = (0..<1000).map { "event-\($0)" }

        // Act
        await withTaskGroup(of: Void.self) { group in
            for name in expected {
                group.addTask { motiq.track(name) }
            }
        }
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames.flatMap { $0 }.sorted() == expected.sorted())
        #expect(transport.maxConcurrentSends == 1)
        #expect(motiq.queuedNames.isEmpty)
    }

}
