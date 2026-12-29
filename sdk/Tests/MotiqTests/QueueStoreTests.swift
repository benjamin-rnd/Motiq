//
//  QueueStoreTests.swift
//  MotiqTests
//

import Foundation
import Testing
@testable import Motiq

struct QueueStoreTests {

    @Test
    func defaultFileIsInItsOwnDirectory() {
        // Arrange
        let expected = URL.applicationSupportDirectory.appending(path: "Motiq/motiq_queue.json")

        // Act
        let fileURL = QueueStore.defaultFileURL

        // Assert
        #expect(fileURL.path() == expected.path())
    }

    @Test
    func loadsNothingWithoutAFile() {
        // Arrange
        let temporary = TemporaryStore()

        // Act
        let events = temporary.store.load()

        // Assert
        #expect(events.isEmpty)
    }

    @Test
    func savesAndLoadsEvents() throws {
        // Arrange
        let temporary = TemporaryStore()

        // Act
        temporary.store.save([.stub("a", properties: ["count": 3]), .stub("b")])
        let events = temporary.store.load()

        // Assert
        let first = try #require(events.first)
        #expect(events.map(\.name) == ["a", "b"])
        #expect(first.id == "event-1")
        #expect(first.userID == "user-1")
        #expect(first.sessionID == "session-1")
        #expect(first.appID == "com.example.app")
        #expect(first.timestamp == "2026-01-02T03:04:05.678Z")
        #expect(first.properties == ["count": 3])
    }

    @Test
    func saveReplacesPreviousEvents() {
        // Arrange
        let temporary = TemporaryStore()
        temporary.store.save([.stub("a"), .stub("b")])

        // Act
        temporary.store.save([.stub("c")])

        // Assert
        #expect(temporary.names == ["c"])
    }

    @Test
    func appendKeepsExistingEventsFirst() {
        // Arrange
        let temporary = TemporaryStore()
        temporary.store.save([.stub("a")])

        // Act
        temporary.store.append([.stub("b"), .stub("c")])

        // Assert
        #expect(temporary.names == ["a", "b", "c"])
    }

    @Test
    func savingEventsCreatesTheFile() {
        // Arrange
        let temporary = TemporaryStore()

        // Act
        temporary.store.save([.stub("a")])

        // Assert
        #expect(temporary.fileExists)
    }

    @Test
    func savingNoEventsRemovesTheFile() {
        // Arrange
        let temporary = TemporaryStore()
        temporary.store.save([.stub("a")])

        // Act
        temporary.store.save([])

        // Assert
        #expect(!temporary.fileExists)
    }

    @Test
    func loadsNothingFromACorruptFile() throws {
        // Arrange
        let temporary = TemporaryStore()
        temporary.store.save([.stub("a")])
        try Data("not json".utf8).write(to: temporary.store.fileURL)

        // Act
        let events = temporary.store.load()

        // Assert
        #expect(events.isEmpty)
    }

    @Test
    func appendReplacesACorruptFile() throws {
        // Arrange
        let temporary = TemporaryStore()
        temporary.store.save([.stub("a")])
        try Data("not json".utf8).write(to: temporary.store.fileURL)

        // Act
        temporary.store.append([.stub("b")])

        // Assert
        #expect(temporary.names == ["b"])
    }

    @Test
    func deletesACorruptFile() throws {
        // Arrange
        let temporary = TemporaryStore()
        temporary.store.save([.stub("a")])
        try Data("not json".utf8).write(to: temporary.store.fileURL)

        // Act
        _ = temporary.store.load()

        // Assert
        #expect(!temporary.fileExists)
    }

    @Test
    func appendDoesNotOverwriteAnUnreadableFile() throws {
        // Arrange
        let temporary = TemporaryStore()
        let path = temporary.store.fileURL.path(percentEncoded: false)
        temporary.store.save([.stub("a")])
        try FileManager.default.setAttributes([.posixPermissions: 0o000], ofItemAtPath: path)

        // Act
        let isPersisted = temporary.store.append([.stub("b")])

        // Assert
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: path)
        #expect(!isPersisted)
        #expect(temporary.names == ["a"])
    }

    @Test
    func appendDropsTheOldestEventsAboveTheLimit() {
        // Arrange
        let temporary = TemporaryStore()
        let store = QueueStore(fileURL: temporary.store.fileURL, maxEvents: 3)
        store.save([.stub("a"), .stub("b")])

        // Act
        let isPersisted = store.append([.stub("c"), .stub("d")])

        // Assert
        #expect(isPersisted)
        #expect(temporary.names == ["b", "c", "d"])
    }

    @Test
    func reportsThatEventsCannotBePersisted() throws {
        // Arrange
        let temporary = TemporaryStore()
        temporary.store.save([.stub("a")])
        let store = QueueStore(fileURL: temporary.store.fileURL.appending(path: "queue.json"))

        // Act
        let isPersisted = store.append([.stub("b")])

        // Assert
        #expect(!isPersisted)
    }

}
