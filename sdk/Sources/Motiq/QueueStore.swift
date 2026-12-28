//
//  QueueStore.swift
//  Motiq
//

import Foundation

struct QueueStore: Sendable {

    let fileURL: URL
    let maxEvents: Int

    init(fileURL: URL = QueueStore.defaultFileURL, maxEvents: Int = 1000) {
        self.fileURL = fileURL
        self.maxEvents = maxEvents
    }

    static var defaultFileURL: URL {
        URL.applicationSupportDirectory
            .appending(path: "Motiq", directoryHint: .isDirectory)
            .appending(path: "motiq_queue.json", directoryHint: .notDirectory)
    }

    func load() -> [Event] {
        do {
            return try read()
        } catch {
            Motiq.report(error)
            return []
        }
    }

    @discardableResult
    func save(_ events: [Event]) -> Bool {
        guard !events.isEmpty else { return delete() }

        do {
            try FileManager.default.createDirectory(
                at: fileURL.deletingLastPathComponent(),
                withIntermediateDirectories: true
            )
            let data = try JSONEncoder().encode(events)
            try data.write(to: fileURL, options: .atomic)
            return true
        } catch {
            Motiq.report(.storeNotWritable(cause: MotiqError.cause(of: error)))
            return false
        }
    }

    @discardableResult
    func append(_ events: [Event]) -> Bool {
        let existing: [Event]
        do {
            existing = try read()
        } catch {
            Motiq.report(error)
            guard error == .storeCorrupt else { return false }
            existing = []
        }

        let all = existing + events
        let overflow = max(0, all.count - maxEvents)
        guard save(Array(all.dropFirst(overflow))) else { return false }

        if overflow > 0 {
            Motiq.report(.storeFull(droppedEvents: overflow))
        }
        return true
    }

    private func read() throws(MotiqError) -> [Event] {
        guard FileManager.default.fileExists(atPath: fileURL.path(percentEncoded: false)) else {
            return []
        }

        let data: Data
        do {
            data = try Data(contentsOf: fileURL)
        } catch {
            throw .storeUnreadable(cause: MotiqError.cause(of: error))
        }

        do {
            return try JSONDecoder().decode([Event].self, from: data)
        } catch {
            delete()
            throw .storeCorrupt
        }
    }

    @discardableResult
    private func delete() -> Bool {
        do {
            try FileManager.default.removeItem(at: fileURL)
            return true
        } catch CocoaError.fileNoSuchFile {
            return true
        } catch {
            Motiq.report(.storeNotDeletable(cause: MotiqError.cause(of: error)))
            return false
        }
    }

}
