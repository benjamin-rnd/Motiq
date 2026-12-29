//
//  ConnectivityMonitorTests.swift
//  MotiqTests
//

import Network
import Testing
@testable import Motiq

struct ConnectivityMonitorTests {

    @Test(arguments: [
        (.wifi, "wifi"),
        (.cellular, "cellular"),
        (.wiredEthernet, "ethernet")
    ] as [(NWInterface.InterfaceType, String)])
    func describesTheInterfaceInUse(used: NWInterface.InterfaceType, expected: String) {
        // Arrange
        let availableTypes: [NWInterface.InterfaceType] = [.wiredEthernet, .cellular, .wifi]

        // Act
        let connectivity = ConnectivityMonitor.describe(
            usesInterfaceType: { $0 == used },
            availableTypes: availableTypes
        )

        // Assert
        #expect(connectivity == expected)
    }

    @Test(arguments: [
        ([.other, .other, .wifi], "wifi"),
        ([.other, .cellular], "cellular"),
        ([.other, .wiredEthernet], "ethernet"),
        ([.other, .cellular, .wifi], "cellular"),
        ([.other], "Unknown"),
        ([], "Unknown")
    ] as [([NWInterface.InterfaceType], String)])
    func describesTheFirstPhysicalInterfaceBehindAVPN(
        availableTypes: [NWInterface.InterfaceType],
        expected: String
    ) {
        // Arrange
        let used = NWInterface.InterfaceType.other

        // Act
        let connectivity = ConnectivityMonitor.describe(
            usesInterfaceType: { $0 == used },
            availableTypes: availableTypes
        )

        // Assert
        #expect(connectivity == expected)
    }

}
