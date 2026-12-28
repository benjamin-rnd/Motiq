//
//  HTTPEventTransportTests.swift
//  MotiqTests
//

import Foundation
import os
import Testing
@testable import Motiq

struct HTTPEventTransportTests {

    // MARK: Request

    @Test
    func sendsASignedPostRequest() async throws {
        // Arrange
        let server = StubServer(status: 201)

        // Act
        let outcome = await server.transport.send([.stub("a")])

        // Assert
        let request = try #require(server.requests.first)
        #expect(outcome == .delivered)
        #expect(request.httpMethod == "POST")
        #expect(request.url?.path() == "/v1/events/batch")
        #expect(request.value(forHTTPHeaderField: "X-Timestamp") != nil)
        #expect(request.value(forHTTPHeaderField: "X-Signature")?.count == 64)
    }

    @Test
    func rejectsABatchThatCannotBeEncoded() async {
        // Arrange
        let server = StubServer(status: 201)

        // Act
        let outcome = await server.transport.send([.stub("a", properties: ["value": .init(Double.nan)])])

        // Assert
        #expect(outcome == .rejected(.encodingFailed))
        #expect(server.requests.isEmpty)
    }

    // MARK: Responses

    @Test(arguments: [400, 413, 422])
    func rejectsABatchWithInvalidContent(status: Int) async {
        // Arrange
        let server = StubServer(status: status, body: #"{"code": "validation_failed", "detail": []}"#)

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .rejected(.batchRejected(status: status, apiCode: "validation_failed")))
    }

    @Test(arguments: [408, 429, 500, 503])
    func retriesWhenTheServerIsUnavailable(status: Int) async {
        // Arrange
        let server = StubServer(status: status, body: #"{"code": "database_error", "detail": "Database error"}"#)

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .retryLater(.serverUnavailable(status: status, apiCode: "database_error")))
    }

    @Test(arguments: [401, 403, 404, 405])
    func retriesWhenTheRequestIsRefused(status: Int) async {
        // Arrange
        let server = StubServer(status: status, body: #"{"code": "invalid_signature", "detail": "Invalid signature"}"#)

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .retryLater(.requestRefused(status: status, apiCode: "invalid_signature")))
    }

    @Test
    func retriesWhenTheTimestampIsOutOfRange() async {
        // Arrange
        let server = StubServer(status: 401, body: #"{"code": "timestamp_out_of_range", "detail": "Late"}"#)

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .retryLater(.timestampOutOfRange))
    }

    @Test(arguments: [200, 204, 418])
    func retriesAfterAnUnexpectedResponse(status: Int) async {
        // Arrange
        let server = StubServer(status: status, body: "<html>Please log in</html>")

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .retryLater(.unexpectedResponse(status: status)))
    }

    @Test(arguments: [301, 302, 307, 308])
    func doesNotFollowRedirects(status: Int) async {
        // Arrange
        let server = StubServer(status: status, location: "https://other.example.com/login")

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .retryLater(.requestRefused(status: status, apiCode: nil)))
        #expect(server.requests.count == 1)
    }

    @Test
    func retriesAfterANetworkError() async {
        // Arrange
        let server = StubServer(error: URLError(.notConnectedToInternet))

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .retryLater(.networkFailed(cause: "NSURLErrorDomain -1009")))
    }

    @Test(arguments: ["", "null", "<html></html>", #"{"code": 7}"#, #"{"code": "Not A Code"}"#])
    func ignoresAForeignErrorBody(body: String) async {
        // Arrange
        let server = StubServer(status: 502, body: body)

        // Act
        let outcome = await server.transport.send([.stub()])

        // Assert
        #expect(outcome == .retryLater(.serverUnavailable(status: 502, apiCode: nil)))
    }

}

private final class StubServer: Sendable {

    struct Response: Sendable {
        var status = 0
        var body = ""
        var location: String?
        var error: URLError?
    }

    let transport: HTTPEventTransport
    private let host = "\(UUID().uuidString.lowercased()).example.com"

    init(status: Int = 0, body: String = "", location: String? = nil, error: URLError? = nil) {
        let sessionConfiguration = URLSessionConfiguration.ephemeral
        sessionConfiguration.protocolClasses = [StubURLProtocol.self]
        transport = HTTPEventTransport(
            configuration: .init(baseURL: URL(string: "https://\(host)")!, apiSecret: "secret"),
            session: URLSession(configuration: sessionConfiguration)
        )
        let response = Response(status: status, body: body, location: location, error: error)
        StubURLProtocol.responses.withLock { $0[host] = response }
    }

    var requests: [URLRequest] {
        StubURLProtocol.requests.withLock { $0[host] ?? [] }
    }

}

private final class StubURLProtocol: URLProtocol {

    static let responses = OSAllocatedUnfairLock<[String: StubServer.Response]>(initialState: [:])
    static let requests = OSAllocatedUnfairLock<[String: [URLRequest]]>(initialState: [:])

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        guard let url = request.url, let host = url.host() else { return }
        let request = request
        Self.requests.withLock { $0[host, default: []].append(request) }

        guard let stub = Self.responses.withLock({ $0[host] }), stub.error == nil else {
            client?.urlProtocol(self, didFailWithError: Self.responses.withLock { $0[host]?.error } ?? URLError(.badURL))
            return
        }

        let headers = stub.location.map { ["Location": $0] }
        let response = HTTPURLResponse(url: url, statusCode: stub.status, httpVersion: nil, headerFields: headers)!
        if let location = stub.location.flatMap(URL.init(string:)) {
            client?.urlProtocol(self, wasRedirectedTo: URLRequest(url: location), redirectResponse: response)
        }
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(stub.body.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

}
