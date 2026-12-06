/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power carried from the battery to the propulsion motor (submerged propulsion).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerSignal {
        #[sysml::attr(unit = "W", tbd_value = "transfer rating not stated in any KB passage")]
        pub power: Quantity<f64>,
    }

    /// Directed electrical output port (connect to `Conjugated<ElectricPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub electric: ElectricPowerSignal,
    }

    /// Typed interface carrying electrical power from the battery to the motor.
    #[sysml::interface]
    pub struct ElectricPowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }
}
