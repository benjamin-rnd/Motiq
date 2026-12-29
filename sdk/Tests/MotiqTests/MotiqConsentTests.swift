//
//  MotiqConsentTests.swift
//  MotiqTests
//

import Foundation
import Testing
@testable import Motiq

@MainActor
struct MotiqConsentTests {

    @MainActor
    private final class ContextReads {
        var count = 0
    }

    private let temporary = TemporaryStore()
    private let transport = FakeTransport()

    private func sessionID(of motiq: Motiq) -> String {
        motiq.state.withLock { $0.sessionID }
    }

    // MARK: Before consent

    @Test
    func isDisabledByDefault() {
        // Arrange
        let consent = TemporaryConsent()

        // Act
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: consent)

        // Assert
        #expect(!motiq.isEnabled)
    }

    @Test
    func recordsNothingBeforeConsent() async {
        // Arrange
        let consent = TemporaryConsent()
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: consent)

        // Act
        motiq.handleWillEnterForeground()
        motiq.track("tapped")
        motiq.handleDidEnterBackground()
        await motiq.startFlush()?.value

        // Assert
        #expect(motiq.queuedNames.isEmpty)
        #expect(transport.batches.isEmpty)
        #expect(!temporary.fileExists)
    }

    @Test
    func readsNoDeviceInformationBeforeConsent() async {
        // Arrange
        let reads = ContextReads()
        let motiq = Motiq.make(
            transport: transport,
            store: temporary.store,
            consent: TemporaryConsent(),
            makeDeviceContext: {
                reads.count += 1
                return .stub
            }
        )

        // Act
        motiq.handleWillEnterForeground()
        motiq.track("tapped")
        try? await Task.sleep(for: .milliseconds(200))

        // Assert
        #expect(reads.count == 0)
        #expect(!motiq.connectivity.hasReportedPath)
    }

    // MARK: Giving consent

    @Test
    func enablingInTheForegroundRecordsALaunchInANewSession() async throws {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: TemporaryConsent())
        motiq.handleWillEnterForeground()
        let previousSessionID = sessionID(of: motiq)
        let enabledAt = Date()

        // Act
        motiq.setEnabled(true)
        await motiq.waitForQueuedEvents(1)

        // Assert
        let event = try #require(motiq.state.withLock { $0.queue }.first)
        let timestamp = try Date(event.timestamp, strategy: Event.timestampFormat)
        #expect(motiq.queuedNames == ["app_launched"])
        #expect(event.userID == "user-1")
        #expect(event.sessionID == sessionID(of: motiq))
        #expect(event.sessionID != previousSessionID)
        #expect(timestamp > enabledAt.addingTimeInterval(-1))
    }

    @Test
    func enablingBeforeTheFirstLaunchRecordsOneLaunch() async {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: TemporaryConsent())

        // Act
        motiq.setEnabled(true)
        motiq.track("early")
        motiq.handleWillEnterForeground()
        await motiq.waitForQueuedEvents(2)

        // Assert
        let events = motiq.state.withLock { $0.queue }
        #expect(events.map(\.name) == ["early", "app_launched"])
        #expect(Set(events.map(\.sessionID)).count == 1)
        #expect(Set(events.map(\.userID)) == ["user-1"])
    }

    @Test
    func enablingInTheBackgroundWaitsForTheForeground() async {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: TemporaryConsent())
        motiq.handleWillEnterForeground()
        motiq.handleDidEnterBackground()
        motiq.setEnabled(true)
        let namesInBackground = motiq.queuedNames

        // Act
        motiq.handleWillEnterForeground()
        await motiq.waitForQueuedEvents(1)

        // Assert
        #expect(namesInBackground.isEmpty)
        #expect(motiq.queuedNames == ["app_launched"])
    }

    @Test
    func enablingAgainKeepsTheSession() async {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: TemporaryConsent())
        motiq.handleWillEnterForeground()
        motiq.setEnabled(true)
        await motiq.waitForQueuedEvents(1)
        let previousSessionID = sessionID(of: motiq)

        // Act
        motiq.setEnabled(true)
        motiq.track("after")

        // Assert
        #expect(motiq.queuedNames == ["app_launched", "after"])
        #expect(sessionID(of: motiq) == previousSessionID)
    }

    @Test(arguments: [true, false])
    func choiceAppliesToTheNextLaunch(isEnabled: Bool) {
        // Arrange
        let consent = TemporaryConsent(isEnabled: !isEnabled)
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: consent)

        // Act
        motiq.setEnabled(isEnabled)
        let relaunched = Motiq.make(transport: transport, store: temporary.store, consent: consent)

        // Assert
        #expect(relaunched.isEnabled == isEnabled)
    }

    // MARK: Withdrawing consent

    @Test
    func disablingDeletesQueuedAndPersistedEvents() async {
        // Arrange
        temporary.store.save([.stub("persisted")])
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("queued")

        // Act
        motiq.setEnabled(false)
        motiq.track("disabled")
        await motiq.startFlush()?.value

        // Assert
        #expect(!motiq.isEnabled)
        #expect(motiq.queuedNames.isEmpty)
        #expect(!motiq.hasFlushTimer)
        #expect(!temporary.fileExists)
        #expect(transport.batches.isEmpty)
    }

    @Test
    func disablingWhileSendingDoesNotPersistTheFailedBatch() async {
        // Arrange
        let gate = Gate()
        let transport = FakeTransport(outcomes: [.retryLater(.networkFailed(cause: "offline"))], gate: gate)
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("sending")
        let task = motiq.startFlush()
        await transport.waitForBatches(1)

        // Act
        motiq.setEnabled(false)
        await gate.open()
        await task?.value

        // Assert
        #expect(!temporary.fileExists)
        #expect(!motiq.isFlushing)
    }

    @Test
    func disablingWhileSendingStopsResendingPersistedEvents() async {
        // Arrange
        temporary.store.save([.stub("persisted")])
        let gate = Gate()
        let transport = FakeTransport(gate: gate)
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("sending")
        let task = motiq.startFlush()
        await transport.waitForBatches(1)

        // Act
        motiq.setEnabled(false)
        await gate.open()
        await task?.value

        // Assert
        #expect(transport.batchNames == [["sending"]])
        #expect(!temporary.fileExists)
    }

    @Test
    func enablingAgainWhileSendingKeepsOnlyNewEvents() async {
        // Arrange
        let gate = Gate()
        let transport = FakeTransport(outcomes: [.retryLater(.networkFailed(cause: "offline"))], gate: gate)
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("sending")
        let task = motiq.startFlush()
        await transport.waitForBatches(1)

        // Act
        motiq.setEnabled(false)
        motiq.setEnabled(true)
        motiq.track("new")
        await gate.open()
        await task?.value

        // Assert
        #expect(transport.batchNames == [["sending"]])
        #expect(motiq.queuedNames == ["new"])
        #expect(!temporary.fileExists)
    }

    @Test
    func disablingDiscardsAPendingLaunch() async {
        // Arrange
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.handleWillEnterForeground()

        // Act
        motiq.setEnabled(false)
        motiq.setEnabled(true)
        await motiq.waitForQueuedEvents(1)
        try? await Task.sleep(for: .milliseconds(1200))

        // Assert
        let events = motiq.state.withLock { $0.queue }
        #expect(events.map(\.name) == ["app_launched"])
        #expect(events.first?.sessionID == sessionID(of: motiq))
    }

    @Test
    func leftoverEventsAreDeletedOnALaunchWithoutConsent() async {
        // Arrange
        temporary.store.save([.stub("leftover")])

        // Act
        let motiq = Motiq.make(transport: transport, store: temporary.store, consent: TemporaryConsent())
        await motiq.startFlush()?.value

        // Assert
        #expect(!temporary.fileExists)
        #expect(transport.batches.isEmpty)
    }

    // MARK: Before configure

    @Test
    func enablingBeforeConfigureHasNoEffect() {
        // Arrange
        let motiq = Motiq.shared

        // Act
        motiq.setEnabled(true)

        // Assert
        #expect(!motiq.isEnabled)
        #expect(UserDefaults.standard.object(forKey: ConsentStore.key) == nil)
    }

}
