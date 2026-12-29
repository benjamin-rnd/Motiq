//
//  Motiq+Lifecycle.swift
//  Motiq
//

import Foundation
import UIKit

enum LifecycleEvent: String {
    case appLaunched = "app_launched"
    case appBackgrounded = "app_backgrounded"
}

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
    func trackAppLaunchIfAlreadyActive() {
        let hasActiveScene = UIApplication.shared.connectedScenes.contains { $0.activationState == .foregroundActive }
        guard hasActiveScene else { return }
        trackAppLaunch(ifLaunchStateIn: [.awaitingFirstLaunch])
    }

    @MainActor
    func handleWillEnterForeground() {
        trackAppLaunch(ifLaunchStateIn: [.awaitingFirstLaunch, .inBackground])
    }

    @MainActor
    private func handleDidBecomeActive() {
        trackAppLaunch(ifLaunchStateIn: [.awaitingFirstLaunch])
    }

    @MainActor
    func handleDidEnterBackground() {
        state.withLock { $0.launchState = .inBackground }
        record(LifecycleEvent.appBackgrounded.rawValue, properties: [:])

        guard let flushTask = startFlush() else { return }

        let backgroundTask = BackgroundTask(name: "Motiq.flush")
        Task { @MainActor in
            await flushTask.value
            backgroundTask.end()
        }
    }

    @MainActor
    func trackAppLaunchAfterEnabling() {
        trackAppLaunch(ifLaunchStateIn: [.inForeground])
    }

    @MainActor
    private func trackAppLaunch(ifLaunchStateIn allowedStates: [LaunchState]) {
        guard allowedStates.contains(state.withLock({ $0.launchState })) else { return }
        guard isEnabled else {
            state.withLock { $0.launchState = .inForeground }
            return
        }

        let context = makeDeviceContext()
        let timestamp = Date()
        let (sessionID, consentPeriod) = state.withLock { state in
            if state.launchState == .inBackground {
                state.sessionID = UUID().uuidString
            }
            state.launchState = .inForeground
            state.deviceContext = context
            return (state.sessionID, state.consentPeriod)
        }

        if connectivity.hasReportedPath {
            recordAppLaunch(context: context, timestamp: timestamp, sessionID: sessionID)
        } else {
            Task { [weak self] in
                await self?.connectivity.waitForFirstPath(timeout: Self.firstPathTimeout)
                guard let self, self.state.withLock({ $0.consentPeriod }) == consentPeriod else { return }
                self.recordAppLaunch(context: context, timestamp: timestamp, sessionID: sessionID)
            }
        }
    }

    private func recordAppLaunch(context: DeviceContext, timestamp: Date, sessionID: String) {
        let properties: [String: any Encodable & Sendable] = [
            "device_model": context.deviceModel,
            "os_version": context.osVersion,
            "app_version": context.appVersion,
            "color_scheme": context.colorScheme,
            "orientation": context.orientation,
            "connectivity": connectivity.current,
            "accessibility_features": context.accessibilityFeatures
        ]

        record(LifecycleEvent.appLaunched.rawValue, properties: properties, timestamp: timestamp, sessionID: sessionID)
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
