//
//  MotiqErrorTests.swift
//  MotiqTests
//

import Foundation
import Testing
@testable import Motiq

struct MotiqErrorTests {

    @Test
    func causeContainsOnlyDomainAndCode() {
        // Arrange
        let error = NSError(domain: "Domain", code: 7, userInfo: [NSLocalizedDescriptionKey: "private"])

        // Act
        let cause = MotiqError.cause(of: error)

        // Assert
        #expect(cause == "Domain 7")
    }

    @Test
    func detailContainsTheCodeOfTheAPI() {
        // Arrange
        let error = MotiqError.requestRefused(status: 401, apiCode: "invalid_signature")

        // Act
        let detail = error.detail

        // Assert
        #expect(detail.hasSuffix("HTTP 401, invalid_signature"))
    }

    @Test
    func onlyTemporaryDeliveryFailuresAreNotLoggedAsErrors() {
        // Arrange
        let temporary: [MotiqError] = [
            .networkFailed(cause: "offline"),
            .serverUnavailable(status: 503, apiCode: nil),
            .timestampOutOfRange
        ]
        let permanent: [MotiqError] = [
            .requestRefused(status: 401, apiCode: nil),
            .batchRejected(status: 422, apiCode: nil),
            .unexpectedResponse(status: 200)
        ]

        // Act
        let temporaryLevels = temporary.map(\.logLevel)
        let permanentLevels = permanent.map(\.logLevel)

        // Assert
        #expect(temporaryLevels.allSatisfy { $0 == .default })
        #expect(permanentLevels.allSatisfy { $0 == .error })
    }

    @Test
    func deliveredMessageDescribesTheBatch() {
        // Arrange
        let batch = Batch(events: [.stub("a"), .stub("b")], origin: .persisted)

        // Act
        let message = batch.deliveredMessage(duration: .milliseconds(184))

        // Assert
        #expect(message == "Batch \(batch.id) (2 events, persisted) delivered: HTTP 201, 184 ms")
    }

}
