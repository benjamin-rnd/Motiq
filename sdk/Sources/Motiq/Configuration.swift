//
//  Configuration.swift
//  Motiq
//

import Foundation

extension Motiq {

    /// The settings a ``Motiq`` instance runs with. They cannot change after the instance is created.
    public struct Configuration: Sendable {

        /// The base URL of your self-hosted Motiq backend (e.g. `https://analytics.example.com`).
        public var baseURL: URL

        /// The secret used to sign requests sent to your Motiq backend.
        ///
        /// Never transmitted over the network: it is used locally to generate an HMAC-SHA256
        /// signature that is sent in the `X-Signature` HTTP header of every request.
        public var apiSecret: String

        /// Identifies this app on your Motiq backend. It is sent with every event, so one backend
        /// can serve several apps. Defaults to the app's bundle identifier.
        ///
        /// Must not be empty. Keep it stable: with a new value, the app counts as a different app.
        public var appID: String

        /// The number of queued events that triggers a flush. Defaults to `10`.
        ///
        /// Lower values reduce data loss on a crash; higher values reduce network overhead.
        /// Values below `1` are treated as `1`.
        public var batchSize: Int

        /// How long queued events wait before they are flushed, regardless of ``batchSize``.
        /// Defaults to 60 seconds.
        public var flushInterval: Duration

        /// When `true`, event batches are printed with `dump()` instead of being sent to the
        /// backend. Useful during development to inspect payloads without polluting your
        /// analytics data. Defaults to `false`.
        public var debugMode: Bool

        /// Creates a configuration to pass to ``Motiq/configure(_:)``.
        ///
        /// Only `baseURL` and `apiSecret` are required.
        ///
        /// - Parameters:
        ///   - baseURL: The base URL of your self-hosted Motiq backend.
        ///   - apiSecret: The secret used to sign requests sent to your Motiq backend.
        ///   - appID: Identifies this app on your Motiq backend. Defaults to the app's bundle identifier.
        ///   - batchSize: The number of queued events that triggers a flush. Defaults to `10`.
        ///   - flushInterval: How long queued events wait before they are flushed. Defaults to 60 seconds.
        ///   - debugMode: Whether event batches are printed instead of being sent. Defaults to `false`.
        public init(
            baseURL: URL,
            apiSecret: String,
            appID: String = Bundle.main.bundleIdentifier ?? "Unknown",
            batchSize: Int = 10,
            flushInterval: Duration = .seconds(60),
            debugMode: Bool = false
        ) {
            self.baseURL = baseURL
            self.apiSecret = apiSecret
            self.appID = appID
            self.batchSize = batchSize
            self.flushInterval = flushInterval
            self.debugMode = debugMode
        }

        var effectiveBatchSize: Int {
            max(1, batchSize)
        }
    }

}
