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

        lifecycleObservers.withLockUnchecked { $0 = [background, foreground] }
    }

    @MainActor
    func trackInitialAppLaunch() {
        let timestamp = Date()
        let (sessionID, context) = state.withLock { ($0.sessionID, $0.deviceContext) }

        Task { [weak self] in
            await self?.connectivity.waitForFirstPath(timeout: Self.firstPathTimeout)
            self?.trackAppLaunch(context: context, timestamp: timestamp, sessionID: sessionID)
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
    private func handleWillEnterForeground() {
        let context = DeviceContext.current()
        let sessionID = UUID().uuidString

        state.withLock { state in
            state.sessionID = sessionID
            state.deviceContext = context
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
