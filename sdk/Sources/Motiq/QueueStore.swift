//
//  QueueStore.swift
//  Motiq
//

import Foundation

struct QueueStore: Sendable {

    let fileURL: URL

    init(fileURL: URL = QueueStore.defaultFileURL) {
        self.fileURL = fileURL
    }

    static var defaultFileURL: URL {
        URL.applicationSupportDirectory
            .appending(path: "motiq_queue.json", directoryHint: .isDirectory)
            .appending(path: "motiq_queue.json", directoryHint: .notDirectory)
    }

    func load() -> [Event] {
        guard FileManager.default.fileExists(atPath: fileURL.path(percentEncoded: false)) else {
            return []
        }

        do {
            let data = try Data(contentsOf: fileURL)
            return try JSONDecoder().decode([Event].self, from: data)
        } catch {
            Motiq.logger.error("Failed to load persisted events: \(error)")
            return []
        }
    }

    func save(_ events: [Event]) {
        guard !events.isEmpty else {
            try? FileManager.default.removeItem(at: fileURL)
            return
        }

        do {
            try FileManager.default.createDirectory(
                at: fileURL.deletingLastPathComponent(),
                withIntermediateDirectories: true
            )
            let data = try JSONEncoder().encode(events)
            try data.write(to: fileURL, options: .atomic)
        } catch {
            Motiq.logger.error("Failed to persist events: \(error)")
        }
    }

    func append(_ events: [Event]) {
        save(load() + events)
    }

}
