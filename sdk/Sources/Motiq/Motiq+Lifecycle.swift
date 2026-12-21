//
//  Motiq+Lifecycle.swift
//  Motiq
//

import Foundation
import UIKit

extension Motiq {

    private static let firstPathTimeout: Duration = .seconds(1)

    @MainActor
    func observeAppLifecycle() {
        let center = NotificationCenter.default

        let background = center.addObserver(
            forName: UIApplication.didEnterBackgroundNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated { self?.handleDidEnterBackground() }
        }

        let foreground = center.addObserver(
            forName: UIApplication.willEnterForegroundNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated { self?.handleWillEnterForeground() }
        }

        let active = center.addObserver(
            forName: UIApplication.didBecomeActiveNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated { self?.handleDidBecomeActive() }
        }

        lifecycleObservers.withLockUnchecked { $0 = [background, foreground, active] }
    }

    @MainActor
    func scheduleInitialAppLaunch() {
        let timestamp = Date()
        state.withLock { state in
            state.pendingInitialLaunch = PendingLaunch(timestamp: timestamp, sessionID: state.sessionID)
        }

        if UIApplication.shared.applicationState == .active {
            handleDidBecomeActive()
        }
    }

    private func trackAppLaunch(context: DeviceContext, timestamp: Date, sessionID: String) {
        let properties: [String: any Sendable] = [
            "device_model": context.deviceModel,
            "os_version": context.osVersion,
            "app_version": context.appVersion,
            "color_scheme": context.colorScheme,
            "orientation": context.orientation,
            "connectivity": connectivity.current,
            "accessibility_features": context.accessibilityFeatures
        ]

        record("app_launched", properties: properties, timestamp: timestamp, sessionID: sessionID)
    }

    @MainActor
    private func handleDidEnterBackground() {
        track("app_backgrounded")

        guard let flushTask = startFlush() else { return }

        let backgroundTask = BackgroundTask(name: "Motiq.flush")
        Task { @MainActor in
            await flushTask.value
            backgroundTask.end()
        }
    }

    @MainActor
    private func handleDidBecomeActive() {
        let context = DeviceContext.current()
        let launch: PendingLaunch? = state.withLock { state in
            guard let launch = state.pendingInitialLaunch else { return nil }
            state.pendingInitialLaunch = nil
            state.deviceContext = context
            return launch
        }
        guard let launch else { return }

        Task { [weak self] in
            await self?.connectivity.waitForFirstPath(timeout: Self.firstPathTimeout)
            self?.trackAppLaunch(context: context, timestamp: launch.timestamp, sessionID: launch.sessionID)
        }
    }

    @MainActor
    private func handleWillEnterForeground() {
        let context = DeviceContext.current()
        let sessionID = UUID().uuidString

        state.withLock { state in
            state.sessionID = sessionID
            state.deviceContext = context
            state.pendingInitialLaunch = nil
        }

        trackAppLaunch(context: context, timestamp: Date(), sessionID: sessionID)
    }

}

@MainActor
private final class BackgroundTask {

    private var identifier: UIBackgroundTaskIdentifier = .invalid

    init(name: String) {
        identifier = UIApplication.shared.beginBackgroundTask(withName: name) { [weak self] in
            self?.end()
        }
    }

    func end() {
        guard identifier != .invalid else { return }
        UIApplication.shared.endBackgroundTask(identifier)
        identifier = .invalid
    }

}
