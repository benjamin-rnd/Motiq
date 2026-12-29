//
//  Models.swift
//  Motiq
//

import AnyCodable
import Foundation

struct Event: Codable {
    let id: String
    let name: String
    let userID: String
    let sessionID: String
    let appID: String
    let timestamp: String
    let properties: [String: AnyCodable]

    enum CodingKeys: String, CodingKey {
        case id = "event_id"
        case name = "event_name"
        case userID = "user_id"
        case sessionID = "session_id"
        case appID = "app_id"
        case timestamp
        case properties
    }
}

extension Event: @unchecked Sendable {}

extension Event {
    static let timestampFormat = Date.ISO8601FormatStyle(includingFractionalSeconds: true)
}

struct EventBatch: Codable, Sendable {
    let events: [Event]
}
