//
//  Motiq+Flush.swift
//  Motiq
//

import Foundation

extension Motiq {

    static let defaultResendBatchSize = 100

    @discardableResult
    func startFlush() -> Task<Void, Never>? {
        guard configuration != nil else { return nil }

        return state.withLock { state in
            state.flushTimer?.cancel()
            state.flushTimer = nil
            if !state.queue.isEmpty {
                state.isFlushRequested = true
            }

            if let running = state.flushTask {
                return running
            }
            guard !state.queue.isEmpty || state.isPurgePending else { return nil }

            let task = Task { await self.runFlushLoop() }
            state.flushTask = task
            return task
        }
    }

    private func runFlushLoop() async {
        while let step = takeNextFlushStep() {
            switch step {
            case .purge:
                store.save([])
            case .deliver(let batch):
                await deliver(batch)
            }
        }
    }

    private enum FlushStep: Sendable {
        case purge
        case deliver([Event])
    }

    private func takeNextFlushStep() -> FlushStep? {
        let batchSize = configuration?.effectiveBatchSize ?? 1

        return state.withLock { state in
            if state.isPurgePending {
                state.isPurgePending = false
                return .purge
            }

            let isDue = state.isFlushRequested || state.queue.count >= batchSize
            state.isFlushRequested = false

            guard isDue, !state.queue.isEmpty else {
                state.flushTask = nil
                if !state.queue.isEmpty, state.flushTimer == nil {
                    state.flushTimer = makeFlushTimer()
                }
                return nil
            }

            state.flushTimer?.cancel()
            state.flushTimer = nil
            let batch = state.queue
            state.queue.removeAll()
            return .deliver(batch)
        }
    }

    private func deliver(_ events: [Event]) async {
        let batch = Batch(events: events, origin: .new)
        let outcome = await send(batch)
        guard !isPurgePending else { return }

        switch outcome {
        case .delivered:
            await deliverPersistedEvents()
        case .notSent:
            break
        case .retryLater(let error):
            let isPersisted = store.append(events)
            Self.report(error, context: "\(batch.summary) \(isPersisted ? "kept for a retry" : "lost")")
        case .rejected(let error):
            Self.report(error, context: "\(batch.summary) dropped")
        }
    }

    private func send(_ batch: Batch) async -> DeliveryOutcome {
        let clock = ContinuousClock()
        let start = clock.now
        let outcome = await transport.send(batch.events)

        if outcome == .delivered {
            let message = batch.deliveredMessage(duration: clock.now - start)
            Self.logger.notice("\(message, privacy: .public)")
        }
        return outcome
    }

    private var isPurgePending: Bool {
        state.withLock { $0.isPurgePending }
    }

    private func deliverPersistedEvents() async {
        let batchSize = max(Self.defaultResendBatchSize, configuration?.effectiveBatchSize ?? 1)
        var remaining = store.load()

        while !remaining.isEmpty, !isPurgePending {
            let batch = Batch(events: Array(remaining.prefix(batchSize)), origin: .persisted)

            switch await send(batch) {
            case .delivered:
                break
            case .notSent:
                return
            case .retryLater(let error):
                Self.report(error, context: "\(batch.summary) kept for a retry")
                return
            case .rejected(let error):
                Self.report(error, context: "\(batch.summary) dropped")
            }

            remaining.removeFirst(batch.events.count)
            store.save(remaining)
        }
    }

    func makeFlushTimer() -> Task<Void, Never> {
        let interval = configuration?.flushInterval ?? .seconds(60)

        return Task { [weak self] in
            try? await Task.sleep(for: interval)
            guard !Task.isCancelled else { return }
            self?.startFlush()
        }
    }

}

struct Batch {

    enum Origin: String {
        case new
        case persisted
    }

    let id = String(UUID().uuidString.prefix(8))
    let events: [Event]
    let origin: Origin

    var summary: String {
        "Batch \(id) (\(events.count) events, \(origin.rawValue))"
    }

    func deliveredMessage(duration: Duration) -> String {
        let milliseconds = Int(duration / .milliseconds(1))
        return "\(summary) delivered: HTTP \(HTTPEventTransport.acceptedStatus), \(milliseconds) ms"
    }

}
