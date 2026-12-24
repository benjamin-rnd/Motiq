//
//  ConfigurationTests.swift
//  MotiqTests
//

import Foundation
import Testing
@testable import Motiq

struct ConfigurationTests {

    @Test
    func usesDocumentedDefaults() {
        // Arrange
        let baseURL = URL(string: "https://analytics.example.com")!

        // Act
        let configuration = Motiq.Configuration(baseURL: baseURL, apiSecret: "secret")

        // Assert
        #expect(configuration.baseURL == baseURL)
        #expect(configuration.apiSecret == "secret")
        #expect(configuration.trackingMode.appID == nil)
        #expect(configuration.batchSize == 10)
        #expect(configuration.flushInterval == .seconds(60))
        #expect(configuration.debugMode == false)
    }

    @Test(arguments: [(-5, 1), (0, 1), (1, 1), (25, 25)])
    func effectiveBatchSizeIsAtLeastOne(batchSize: Int, expected: Int) {
        // Arrange
        let baseURL = URL(string: "https://analytics.example.com")!
        let configuration = Motiq.Configuration(baseURL: baseURL, apiSecret: "secret", batchSize: batchSize)

        // Act
        let effectiveBatchSize = configuration.effectiveBatchSize

        // Assert
        #expect(effectiveBatchSize == expected)
    }

    @Test
    func singleAppModeHasNoAppID() {
        // Arrange
        let mode = Motiq.TrackingMode.singleApp

        // Act
        let appID = mode.appID

        // Assert
        #expect(appID == nil)
    }

    @Test
    func crossAppModeProvidesTheAppID() {
        // Arrange
        let mode = Motiq.TrackingMode.crossApp(appId: "com.example.app")

        // Act
        let appID = mode.appID

        // Assert
        #expect(appID == "com.example.app")
    }

}
