//
//  ModelsTests.swift
//  MotiqTests
//

import AnyCodable
import Foundation
import Testing
@testable import Motiq

struct ModelsTests {

    private struct DecodedProperties: Decodable, Equatable {
        let string: String
        let int: Int
        let double: Double
        let bool: Bool
        let list: [String]
        let nested: [String: Int]
    }

    private func jsonObject(_ value: some Encodable) throws -> [String: Any] {
        let data = try JSONEncoder().encode(value)
        return try #require(JSONSerialization.jsonObject(with: data) as? [String: Any])
    }

    @Test
    func eventUsesTheKeysTheAPIExpects() throws {
        // Arrange
        let event = Event.stub("tapped", properties: ["screen": "home"])

        // Act
        let json = try jsonObject(event)

        // Assert
        let keys: Set = ["event_id", "event_name", "user_id", "session_id", "app_id", "timestamp", "properties"]
        #expect(Set(json.keys) == keys)
        #expect(json["event_id"] as? String == "event-1")
        #expect(json["event_name"] as? String == "tapped")
        #expect(json["user_id"] as? String == "user-1")
        #expect(json["session_id"] as? String == "session-1")
        #expect(json["app_id"] as? String == "com.example.app")
        #expect(json["timestamp"] as? String == "2026-01-02T03:04:05.678Z")
        #expect(json["properties"] as? [String: String] == ["screen": "home"])
    }

    @Test
    func batchWrapsEventsInOrder() throws {
        // Arrange
        let batch = EventBatch(events: [.stub("a"), .stub("b")])

        // Act
        let json = try jsonObject(batch)

        // Assert
        let events = try #require(json["events"] as? [[String: Any]])
        #expect(Array(json.keys) == ["events"])
        #expect(events.map { $0["event_name"] as? String } == ["a", "b"])
    }

    @Test
    func propertiesKeepTheirTypesAfterARoundTrip() throws {
        // Arrange
        let event = Event.stub(properties: [
            "string": "text",
            "int": 42,
            "double": 1.5,
            "bool": true,
            "list": ["a", "b"],
            "nested": ["count": 3]
        ])

        // Act
        let decoded = try JSONDecoder().decode(Event.self, from: JSONEncoder().encode(event))
        let properties = try JSONDecoder().decode(
            DecodedProperties.self,
            from: JSONEncoder().encode(decoded.properties)
        )

        // Assert
        #expect(properties == DecodedProperties(
            string: "text",
            int: 42,
            double: 1.5,
            bool: true,
            list: ["a", "b"],
            nested: ["count": 3]
        ))
    }

}
