//
//  ConsentStore.swift
//  Motiq
//

import Foundation

struct ConsentStore: @unchecked Sendable {

    static let key = "Motiq.isTrackingEnabled"

    let defaults: UserDefaults

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
    }

    func load() -> Bool {
        defaults.bool(forKey: Self.key)
    }

    func save(_ isEnabled: Bool) {
        defaults.set(isEnabled, forKey: Self.key)
    }

}
