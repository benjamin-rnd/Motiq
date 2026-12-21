//
//  Motiq+Flush.swift
//  Motiq
//

import Foundation

extension Motiq {

    @discardableResult
    func startFlush() -> Task<Void, Never>? {
        guard configuration != nil else { return nil }

        return state.withLock { state in
            state.flushTimer?.cancel()
            state.flushTimer = nil

            if let running = state.flushTask {
                state.isFlushRequested = true
                return running
            }
            guard !state.queue.isEmpty else { return nil }

            state.isFlushRequested = true
            let task = Task { await self.runFlushLoop() }
            state.flushTask = task
            return task
        }
    }

    private func runFlushLoop() async {
        while let batch = takeNextBatch() {
            await deliver(batch)
        }
    }

    private func takeNextBatch() -> [Event]? {
        let batchSize = configuration?.effectiveBatchSize ?? 1

        return state.withLock { state in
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
            return batch
        }
    }

    private func deliver(_ batch: [Event]) async {
        switch await transport.send(batch) {
        case .delivered:
            await deliverPersistedEvents()
        case .retryLater(let reason):
            Self.logger.notice("Batch not delivered (\(reason, privacy: .public)), persisting it for a retry")
            store.append(batch)
        case .rejected(let reason):
            Self.logger.error("Batch rejected (\(reason, privacy: .public)), dropping \(batch.count) events")
        }
    }

    private func deliverPersistedEvents() async {
        let batchSize = configuration?.effectiveBatchSize ?? 1
        var remaining = store.load()

        while !remaining.isEmpty {
            let chunk = Array(remaining.prefix(batchSize))

            switch await transport.send(chunk) {
            case .delivered:
                break
            case .retryLater(let reason):
                Self.logger.notice("Persisted events not delivered (\(reason, privacy: .public)), keeping them")
                return
            case .rejected(let reason):
                Self.logger.error("Persisted events rejected (\(reason, privacy: .public)), dropping \(chunk.count) events")
            }

            remaining.removeFirst(chunk.count)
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
