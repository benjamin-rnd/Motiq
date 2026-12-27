//
//  EventTransport.swift
//  Motiq
//

import CryptoKit
import Foundation

enum DeliveryOutcome: Equatable {
    case delivered
    case notSent
    case retryLater(MotiqError)
    case rejected(MotiqError)
}

protocol EventTransport: Sendable {
    func send(_ events: [Event]) async -> DeliveryOutcome
}

struct HTTPEventTransport: EventTransport {

    static let acceptedStatus = 201

    // Short enough for a failed batch to be persisted before the app's background time runs out
    private static let timeout: TimeInterval = 20

    let endpoint: URL
    let apiSecret: String
    let session: URLSession

    init(configuration: Motiq.Configuration, session: URLSession = .shared) {
        self.endpoint = configuration.baseURL.appending(path: "v1/events/batch")
        self.apiSecret = configuration.apiSecret
        self.session = session
    }

    func send(_ events: [Event]) async -> DeliveryOutcome {
        let payload: Data
        do {
            payload = try JSONEncoder().encode(EventBatch(events: events))
        } catch {
            return .rejected(.encodingFailed)
        }

        let timestamp = String(Int(Date().timeIntervalSince1970))

        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = Self.timeout
        request.setValue(timestamp, forHTTPHeaderField: "X-Timestamp")
        request.setValue(signature(for: payload, timestamp: timestamp), forHTTPHeaderField: "X-Signature")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = payload

        do {
            let (body, response) = try await session.data(for: request, delegate: RedirectBlocker())
            guard let httpResponse = response as? HTTPURLResponse else {
                return .retryLater(.unexpectedResponse(status: nil))
            }
            return Self.outcome(status: httpResponse.statusCode, body: body)
        } catch {
            return .retryLater(.networkFailed(cause: MotiqError.cause(of: error)))
        }
    }

    // Only 201 confirms that the API stored the batch; a proxy or captive portal may answer with 200
    static func outcome(status: Int, body: Data) -> DeliveryOutcome {
        let apiCode = apiCode(in: body)

        switch status {
        case acceptedStatus:
            return .delivered
        case 400, 413, 422:
            return .rejected(.batchRejected(status: status, apiCode: apiCode))
        case 401 where apiCode == "timestamp_out_of_range":
            return .retryLater(.timestampOutOfRange)
        case 408, 429, 500...599:
            return .retryLater(.serverUnavailable(status: status, apiCode: apiCode))
        case 300...399, 401, 403, 404, 405:
            return .retryLater(.requestRefused(status: status, apiCode: apiCode))
        default:
            return .retryLater(.unexpectedResponse(status: status))
        }
    }

    private static func apiCode(in body: Data) -> String? {
        struct ErrorBody: Decodable {
            let code: String
        }

        guard
            let code = try? JSONDecoder().decode(ErrorBody.self, from: body).code,
            code.wholeMatch(of: /[a-z_]{1,40}/) != nil
        else { return nil }
        return code
    }

    private func signature(for payload: Data, timestamp: String) -> String {
        let message = Data(timestamp.utf8) + payload
        let key = SymmetricKey(data: Data(apiSecret.utf8))
        let code = HMAC<SHA256>.authenticationCode(for: message, using: key)
        return code.map { String(format: "%02x", $0) }.joined()
    }

}

// URLSession would turn a redirected POST into a GET without the events.
private final class RedirectBlocker: NSObject, URLSessionTaskDelegate {

    func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest,
        completionHandler: @escaping (URLRequest?) -> Void
    ) {
        completionHandler(nil)
    }

}

struct DebugEventTransport: EventTransport {

    func send(_ events: [Event]) async -> DeliveryOutcome {
        print("Motiq debug mode: batch not sent to the backend. Batch payload:")
        dump(EventBatch(events: events))
        return .notSent
    }

}
