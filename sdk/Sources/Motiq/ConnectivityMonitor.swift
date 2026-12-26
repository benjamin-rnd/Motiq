//
//  ConnectivityMonitor.swift
//  Motiq
//

import Foundation
import Network
import os

final class ConnectivityMonitor: Sendable {

    private let monitor = OSAllocatedUnfairLock<NWPathMonitor?>(uncheckedState: nil)
    private let latest = OSAllocatedUnfairLock<String?>(initialState: nil)

    var current: String {
        latest.withLock { $0 } ?? "Unknown"
    }

    func start() {
        let monitor = NWPathMonitor()
        let isAlreadyRunning = self.monitor.withLockUnchecked { current in
            guard current == nil else { return true }
            current = monitor
            return false
        }
        guard !isAlreadyRunning else { return }

        monitor.pathUpdateHandler = { [latest] path in
            let connectivity = Self.describe(path)
            latest.withLock { $0 = connectivity }
        }
        monitor.start(queue: DispatchQueue(label: "Motiq.ConnectivityMonitor"))
    }

    func stop() {
        let running = monitor.withLockUnchecked { current in
            defer { current = nil }
            return current
        }
        running?.cancel()
        latest.withLock { $0 = nil }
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
        monitor.withLockUnchecked { $0?.cancel() }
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
