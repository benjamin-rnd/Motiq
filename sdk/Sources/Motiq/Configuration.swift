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

        /// Whether events are attributed to a single app or shared across multiple apps
        /// on the same Motiq backend. Defaults to ``TrackingMode/singleApp``.
        public var trackingMode: TrackingMode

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
        ///   - trackingMode: Whether events are attributed to a single app or shared across
        ///     multiple apps. Defaults to ``TrackingMode/singleApp``.
        ///   - batchSize: The number of queued events that triggers a flush. Defaults to `10`.
        ///   - flushInterval: How long queued events wait before they are flushed. Defaults to 60 seconds.
        ///   - debugMode: Whether event batches are printed instead of being sent. Defaults to `false`.
        public init(
            baseURL: URL,
            apiSecret: String,
            trackingMode: TrackingMode = .singleApp,
            batchSize: Int = 10,
            flushInterval: Duration = .seconds(60),
            debugMode: Bool = false
        ) {
            self.baseURL = baseURL
            self.apiSecret = apiSecret
            self.trackingMode = trackingMode
            self.batchSize = batchSize
            self.flushInterval = flushInterval
            self.debugMode = debugMode
        }

        var effectiveBatchSize: Int {
            max(1, batchSize)
        }
    }

    /// Controls whether events are attributed to a single app or across multiple apps on the same Motiq backend.
    public enum TrackingMode: Sendable {

        /// Tracks events for this app only. This is the default.
        case singleApp

        /// Tracks events across multiple apps sharing the same Motiq backend.
        /// The provided `appId` (e.g. your Bundle ID) is included in every event payload
        /// and stored in the database, allowing cross-app analysis.
        ///
        /// - Parameter appId: A stable identifier for this app, typically the Bundle ID.
        case crossApp(appId: String)

        var appID: String? {
            switch self {
            case .singleApp: nil
            case .crossApp(let appId): appId
            }
        }
    }

}
