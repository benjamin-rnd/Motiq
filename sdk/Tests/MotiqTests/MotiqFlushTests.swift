//
//  MotiqFlushTests.swift
//  MotiqTests
//

import Foundation
import Testing
@testable import Motiq

@MainActor
struct MotiqFlushTests {

    private let temporary = TemporaryStore()

    // MARK: Triggers

    @Test
    func flushWithAnEmptyQueueSendsNothing() {
        // Arrange
        let transport = FakeTransport()
        let motiq = Motiq.make(transport: transport, store: temporary.store)

        // Act
        let task = motiq.startFlush()

        // Assert
        #expect(task == nil)
        #expect(transport.batches.isEmpty)
    }

    @Test
    func flushSendsAllQueuedEventsAsOneBatch() async {
        // Arrange
        let transport = FakeTransport()
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("a")
        motiq.track("b")

        // Act
        motiq.flush()
        await transport.waitForBatches(1)

        // Assert
        #expect(transport.batchNames == [["a", "b"]])
        #expect(motiq.queuedNames.isEmpty)
        #expect(!motiq.hasFlushTimer)
    }

    @Test
    func waitsForTheTimerBelowTheBatchSize() {
        // Arrange
        let transport = FakeTransport()
        let motiq = Motiq.make(transport: transport, store: temporary.store, batchSize: 3)

        // Act
        motiq.track("a")
        motiq.track("b")

        // Assert
        #expect(motiq.queuedNames == ["a", "b"])
        #expect(motiq.hasFlushTimer)
        #expect(!motiq.isFlushing)
    }

    @Test
    func flushesWhenTheBatchSizeIsReached() async {
        // Arrange
        let transport = FakeTransport()
        let motiq = Motiq.make(transport: transport, store: temporary.store, batchSize: 3)
        motiq.track("a")
        motiq.track("b")

        // Act
        motiq.track("c")
        await transport.waitForBatches(1)

        // Assert
        #expect(transport.batchNames == [["a", "b", "c"]])
    }

    @Test
    func flushesAfterTheFlushInterval() async {
        // Arrange
        let transport = FakeTransport()
        let motiq = Motiq.make(transport: transport, store: temporary.store, flushInterval: .milliseconds(50))

        // Act
        motiq.track("a")
        await transport.waitForBatches(1)

        // Assert
        #expect(transport.batchNames == [["a"]])
    }

    // MARK: Flush loop

    @Test
    func eventsTrackedWhileSendingWaitForTheNextFlush() async {
        // Arrange
        let gate = Gate()
        let transport = FakeTransport(gate: gate)
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("a")
        let task = motiq.startFlush()
        await transport.waitForBatches(1)

        // Act
        motiq.track("b")
        await gate.open()
        await task?.value

        // Assert
        #expect(transport.batchNames == [["a"]])
        #expect(motiq.queuedNames == ["b"])
        #expect(motiq.hasFlushTimer)
        #expect(!motiq.isFlushing)
    }

    @Test
    func flushWhileSendingIsHandledByTheRunningLoop() async {
        // Arrange
        let gate = Gate()
        let transport = FakeTransport(gate: gate)
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("a")
        let first = motiq.startFlush()
        await transport.waitForBatches(1)
        motiq.track("b")

        // Act
        let second = motiq.startFlush()
        await gate.open()
        await first?.value

        // Assert
        #expect(first == second)
        #expect(transport.batchNames == [["a"], ["b"]])
        #expect(transport.maxConcurrentSends == 1)
        #expect(motiq.queuedNames.isEmpty)
    }

    // MARK: Delivery outcomes

    @Test
    func persistsTheBatchForARetry() async {
        // Arrange
        let transport = FakeTransport(outcomes: [.retryLater(.networkFailed(cause: "offline"))])
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("a")
        motiq.track("b")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(temporary.names == ["a", "b"])
        #expect(motiq.queuedNames.isEmpty)
    }

    @Test
    func resendsAnEventWithTheSameID() async {
        // Arrange
        let transport = FakeTransport(outcomes: [.retryLater(.networkFailed(cause: "timeout"))])
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("first")
        await motiq.startFlush()?.value

        // Act
        motiq.track("second")
        await motiq.startFlush()?.value

        // Assert
        let ids = transport.batches.map { $0.map(\.id) }
        #expect(transport.batchNames == [["first"], ["second"], ["first"]])
        #expect(ids.first == ids.last)
    }

    @Test
    func dropsARejectedBatch() async {
        // Arrange
        let transport = FakeTransport(outcomes: [.rejected(.batchRejected(status: 422, apiCode: nil))])
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("a")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [["a"]])
        #expect(!temporary.fileExists)
        #expect(motiq.queuedNames.isEmpty)
    }

    // MARK: Persisted events

    @Test
    func resendsPersistedEventsInChunksAfterADelivery() async {
        // Arrange
        let persisted = (0..<250).map { "p\($0)" }
        temporary.store.save(persisted.map { .stub($0) })
        let transport = FakeTransport()
        let motiq = Motiq.make(transport: transport, store: temporary.store, batchSize: 2)
        motiq.track("new")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [
            ["new"],
            Array(persisted[0..<100]),
            Array(persisted[100..<200]),
            Array(persisted[200..<250])
        ])
        #expect(!temporary.fileExists)
    }

    @Test
    func resendsInChunksOfTheBatchSizeWhenItIsLarger() async {
        // Arrange
        let persisted = (0..<200).map { "p\($0)" }
        temporary.store.save(persisted.map { .stub($0) })
        let transport = FakeTransport()
        let motiq = Motiq.make(transport: transport, store: temporary.store, batchSize: 150)
        motiq.track("new")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [["new"], Array(persisted[0..<150]), Array(persisted[150..<200])])
        #expect(!temporary.fileExists)
    }

    @Test
    func doesNotResendPersistedEventsAfterAFailure() async {
        // Arrange
        temporary.store.save([.stub("p1")])
        let transport = FakeTransport(outcomes: [.retryLater(.networkFailed(cause: "offline"))])
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("new")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [["new"]])
        #expect(temporary.names == ["p1", "new"])
    }

    @Test
    func keepsPersistedEventsThatWereNotDelivered() async {
        // Arrange
        let persisted = (0..<250).map { "p\($0)" }
        temporary.store.save(persisted.map { .stub($0) })
        let transport = FakeTransport(outcomes: [.delivered, .delivered, .retryLater(.networkFailed(cause: "offline"))])
        let motiq = Motiq.make(transport: transport, store: temporary.store, batchSize: 2)
        motiq.track("new")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [["new"], Array(persisted[0..<100]), Array(persisted[100..<200])])
        #expect(temporary.names == Array(persisted[100...]))
    }

    @Test
    func dropsRejectedPersistedEventsAndContinues() async {
        // Arrange
        let persisted = (0..<150).map { "p\($0)" }
        temporary.store.save(persisted.map { .stub($0) })
        let transport = FakeTransport(outcomes: [.delivered, .rejected(.batchRejected(status: 422, apiCode: nil))])
        let motiq = Motiq.make(transport: transport, store: temporary.store, batchSize: 2)
        motiq.track("new")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [["new"], Array(persisted[0..<100]), Array(persisted[100..<150])])
        #expect(!temporary.fileExists)
    }

    @Test
    func keepsPersistedEventsWhenTheBatchWasNotSent() async {
        // Arrange
        temporary.store.save([.stub("p1")])
        let transport = FakeTransport(outcomes: [.notSent])
        let motiq = Motiq.make(transport: transport, store: temporary.store)
        motiq.track("new")

        // Act
        await motiq.startFlush()?.value

        // Assert
        #expect(transport.batchNames == [["new"]])
        #expect(temporary.names == ["p1"])
        #expect(motiq.queuedNames.isEmpty)
    }

}
