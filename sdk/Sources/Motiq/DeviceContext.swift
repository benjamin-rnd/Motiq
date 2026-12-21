//
//  DeviceContext.swift
//  Motiq
//

import DeviceKit
import Foundation
import UIKit

struct DeviceContext: Sendable {

    let userID: String
    let deviceModel: String
    let osVersion: String
    let appVersion: String
    let colorScheme: String
    let orientation: String
    let accessibilityFeatures: [String]

    static let unknown = DeviceContext(
        userID: "Unknown",
        deviceModel: "Unknown",
        osVersion: "Unknown",
        appVersion: "Unknown",
        colorScheme: "Unknown",
        orientation: "Unknown",
        accessibilityFeatures: []
    )

    @MainActor
    static func current() -> DeviceContext {
        let device = UIDevice.current

        return DeviceContext(
            userID: device.identifierForVendor?.uuidString ?? "Unknown",
            deviceModel: currentDeviceModel(),
            osVersion: device.systemVersion,
            appVersion: Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "Unknown",
            colorScheme: currentTraitCollection().userInterfaceStyle == .dark ? "dark" : "light",
            orientation: device.orientation.isLandscape ? "landscape" : "portrait",
            accessibilityFeatures: currentAccessibilityFeatures()
        )
    }

    private static func currentDeviceModel() -> String {
        if case .unknown = Device.current {
            return "Unknown"
        }
        return Device.current.safeDescription
    }

    @MainActor
    private static func currentTraitCollection() -> UITraitCollection {
        let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        let scene = scenes.first { $0.activationState == .foregroundActive } ?? scenes.first
        return scene?.traitCollection ?? UITraitCollection.current
    }

    @MainActor
    private static func currentAccessibilityFeatures() -> [String] {
        var features: [String] = []
        if UIAccessibility.isBoldTextEnabled { features.append("bold_text") }
        if UIAccessibility.isDarkerSystemColorsEnabled { features.append("darker_system_colors") }
        if UIAccessibility.isReduceMotionEnabled { features.append("reduce_motion") }
        if UIAccessibility.isReduceTransparencyEnabled { features.append("reduce_transparency") }
        if UIAccessibility.isVoiceOverRunning { features.append("voice_over") }
        return features
    }

}
