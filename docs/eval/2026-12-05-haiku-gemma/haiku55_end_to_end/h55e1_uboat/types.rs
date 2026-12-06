/// Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power flow from the battery bank to the electric motors.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPower {
        #[sysml::attr(unit = "W", tbd_value = "skeleton: electric power rating")]
        pub power: Quantity<f64>,
    }

    /// Combustion air drawn through the snorkel head to the diesel intakes.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirFlow {
        #[sysml::attr(unit = "m/s", tbd_value = "skeleton: air flow speed at intake")]
        pub speed: Quantity<f64>,
    }

    /// Electrical port (out at the battery, conjugated at the motor).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub power: ElectricPower,
    }

    /// Air port (out at the snorkel, conjugated at the diesel engine).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirIntakePort {
        #[sysml::out_item]
        pub air: AirFlow,
    }

    /// Electrical power link from battery to motor.
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }

    /// Air link from snorkel head to diesel engine intake.
    #[sysml::interface]
    pub struct AirIntakeLink {
        #[sysml::end]
        pub source: AirIntakePort,
        #[sysml::end]
        pub sink: Conjugated<AirIntakePort>,
    }
}
