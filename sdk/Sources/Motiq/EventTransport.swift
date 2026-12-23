//
//  EventTransport.swift
//  Motiq
//

import CryptoKit
import Foundation

enum DeliveryOutcome: Sendable {
    case delivered
    case retryLater(reason: String)
    case rejected(reason: String)
}

protocol EventTransport: Sendable {
    func send(_ events: [Event]) async -> DeliveryOutcome
}

struct HTTPEventTransport: EventTransport {

    let endpoint: URL
    let apiSecret: String

    init(configuration: Motiq.Configuration) {
        self.endpoint = configuration.baseURL.appending(path: "v1/events/batch")
        self.apiSecret = configuration.apiSecret
    }

    func send(_ events: [Event]) async -> DeliveryOutcome {
        let payload: Data
        do {
            payload = try JSONEncoder().encode(EventBatch(events: events))
        } catch {
            return .rejected(reason: "encoding failed: \(error)")
        }

        let timestamp = String(Int(Date().timeIntervalSince1970))

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue(timestamp, forHTTPHeaderField: "X-Timestamp")
        request.setValue(signature(for: payload, timestamp: timestamp), forHTTPHeaderField: "X-Signature")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = payload

        do {
            let (_, response) = try await URLSession.shared.data(for: request)
            guard let httpResponse = response as? HTTPURLResponse else {
                return .retryLater(reason: "response is not an HTTP response")
            }

            switch httpResponse.statusCode {
            case 200...299:
                return .delivered
            case 400...499:
                return .rejected(reason: "client error \(httpResponse.statusCode)")
            default:
                return .retryLater(reason: "server error \(httpResponse.statusCode)")
            }
        } catch {
            return .retryLater(reason: "network error: \(error.localizedDescription)")
        }
    }

    private func signature(for payload: Data, timestamp: String) -> String {
        let message = Data(timestamp.utf8) + payload
        let key = SymmetricKey(data: Data(apiSecret.utf8))
        let code = HMAC<SHA256>.authenticationCode(for: message, using: key)
        return code.map { String(format: "%02x", $0) }.joined()
    }

}

struct DebugEventTransport: EventTransport {

    func send(_ events: [Event]) async -> DeliveryOutcome {
        print("Motiq debug mode: batch not sent to the backend. Batch payload:")
        dump(EventBatch(events: events))
        return .delivered
    }

}
