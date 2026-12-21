//
//  ConnectivityMonitor.swift
//  Motiq
//

import Foundation
import Network
import os

final class ConnectivityMonitor: Sendable {

    private let monitor = NWPathMonitor()
    private let latest = OSAllocatedUnfairLock<String?>(initialState: nil)

    var current: String {
        latest.withLock { $0 } ?? "Unknown"
    }

    func start() {
        monitor.pathUpdateHandler = { [latest] path in
            let connectivity = Self.describe(path)
            latest.withLock { $0 = connectivity }
        }
        monitor.start(queue: DispatchQueue(label: "Motiq.ConnectivityMonitor"))
    }

    var hasReportedPath: Bool {
        latest.withLock { $0 != nil }
    }

    func waitForFirstPath(timeout: Duration) async {
        let clock = ContinuousClock()
        let deadline = clock.now + timeout

        while latest.withLock({ $0 }) == nil, clock.now < deadline {
            try? await Task.sleep(for: .milliseconds(20))
        }
    }

    deinit {
        monitor.cancel()
    }

    private static func describe(_ path: NWPath) -> String {
        guard path.status == .satisfied else { return "Unknown" }

        if path.usesInterfaceType(.wifi) {
            return "wifi"
        } else if path.usesInterfaceType(.cellular) {
            return "cellular"
        } else if path.usesInterfaceType(.wiredEthernet) {
            return "ethernet"
        } else {
            return "Unknown"
        }
    }

}
