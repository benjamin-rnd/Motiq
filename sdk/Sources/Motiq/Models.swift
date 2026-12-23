//
//  Models.swift
//  Motiq
//

import AnyCodable

struct Event: Codable {
    let name: String
    let userID: String
    let sessionID: String
    let appID: String?
    let timestamp: String
    let properties: [String: AnyCodable]

    enum CodingKeys: String, CodingKey {
        case name = "event_name"
        case userID = "user_id"
        case sessionID = "session_id"
        case appID = "app_id"
        case timestamp
        case properties
    }
}

extension Event: @unchecked Sendable {}

struct EventBatch: Codable, Sendable {
    let events: [Event]
}
