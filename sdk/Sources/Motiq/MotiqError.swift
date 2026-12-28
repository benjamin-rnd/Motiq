//
//  MotiqError.swift
//  Motiq
//

import Foundation
import os

enum MotiqError: Error, Equatable {

    // Usage
    case notConfigured
    case alreadyConfigured
    case propertyNotEncodable(property: String, event: String)
    case reservedEventName(String)

    // Delivery
    case encodingFailed
    case networkFailed(cause: String)
    case serverUnavailable(status: Int, apiCode: String?)
    case timestampOutOfRange
    case requestRefused(status: Int, apiCode: String?)
    case batchRejected(status: Int, apiCode: String?)
    case unexpectedResponse(status: Int?)

    // Storage
    case storeUnreadable(cause: String)
    case storeCorrupt
    case storeNotWritable(cause: String)
    case storeNotDeletable(cause: String)
    case storeFull(droppedEvents: Int)

    var code: String {
        switch self {
        case .notConfigured: "not_configured"
        case .alreadyConfigured: "already_configured"
        case .propertyNotEncodable: "property_not_encodable"
        case .reservedEventName: "reserved_event_name"
        case .encodingFailed: "encoding_failed"
        case .networkFailed: "network_failed"
        case .serverUnavailable: "server_unavailable"
        case .timestampOutOfRange: "timestamp_out_of_range"
        case .requestRefused: "request_refused"
        case .batchRejected: "batch_rejected"
        case .unexpectedResponse: "unexpected_response"
        case .storeUnreadable: "store_unreadable"
        case .storeCorrupt: "store_corrupt"
        case .storeNotWritable: "store_not_writable"
        case .storeNotDeletable: "store_not_deletable"
        case .storeFull: "store_full"
        }
    }

    var detail: String {
        switch self {
        case .notConfigured:
            "Motiq.shared was used before Motiq.configure(_:); the call has no effect"
        case .alreadyConfigured:
            "Motiq.configure(_:) was called more than once; the call is ignored"
        case .propertyNotEncodable(let property, let event):
            "Dropped property \(property) of event \(event): not encodable as JSON"
        case .reservedEventName(let name):
            "Dropped event \(name): the name is reserved for an event Motiq records by itself"
        case .encodingFailed:
            "The batch cannot be encoded as JSON"
        case .networkFailed(let cause):
            "The request failed: \(cause)"
        case .serverUnavailable(let status, let apiCode):
            "The server cannot accept events right now: \(Self.describe(status, apiCode))"
        case .timestampOutOfRange:
            "The device time differs too much from the server time"
        case .requestRefused(let status, let apiCode):
            "The server refused the request, check baseURL and apiSecret: \(Self.describe(status, apiCode))"
        case .batchRejected(let status, let apiCode):
            "The server rejected the content of the batch: \(Self.describe(status, apiCode))"
        case .unexpectedResponse(let status):
            "The response does not come from a Motiq API, check baseURL: \(status.map { "HTTP \($0)" } ?? "not HTTP")"
        case .storeUnreadable(let cause):
            "Persisted events cannot be read right now: \(cause)"
        case .storeCorrupt:
            "Persisted events are corrupt and were deleted"
        case .storeNotWritable(let cause):
            "Events cannot be persisted: \(cause)"
        case .storeNotDeletable(let cause):
            "Persisted events cannot be deleted: \(cause)"
        case .storeFull(let droppedEvents):
            "Too many persisted events, dropped the \(droppedEvents) oldest"
        }
    }

    var logLevel: OSLogType {
        switch self {
        case .networkFailed, .serverUnavailable, .timestampOutOfRange: .default
        default: .error
        }
    }

    static func cause(of error: any Error) -> String {
        let error = error as NSError
        return "\(error.domain) \(error.code)"
    }

    private static func describe(_ status: Int, _ apiCode: String?) -> String {
        guard let apiCode else { return "HTTP \(status)" }
        return "HTTP \(status), \(apiCode)"
    }

}

extension Motiq {

    static func report(_ error: MotiqError, context: String? = nil) {
        let message = [context, "\(error.detail) [\(error.code)]"].compactMap(\.self).joined(separator: ": ")
        logger.log(level: error.logLevel, "\(message, privacy: .public)")
    }

}
