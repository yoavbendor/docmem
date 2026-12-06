/// Layer 1 — `TypeViiUboatTypes`: payloads, ports and interfaces shared by the Type VII model.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Mechanical shaft power flow from a diesel engine or electric motor to a propeller shaft.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPower {
        #[sysml::attr(unit = "W", tbd_value = "shaft power flow is not a single stated value in the sources")]
        pub power: Quantity<f64>,
    }

    /// Electrical power flow from the battery bank to the electric motors.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPower {
        #[sysml::attr(unit = "W", tbd_value = "electric power flow is not a single stated value in the sources")]
        pub power: Quantity<f64>,
    }

    /// Air drawn through the snorkel head to the diesel engines while submerged at periscope depth.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct IntakeAir {
        #[sysml::attr(unit = "Pa", tbd_value = "intake air pressure is not stated in the sources")]
        pub pressure: Quantity<f64>,
    }

    /// Torpedo transferred from the torpedo stowage to a torpedo tube.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoRound {
        #[sysml::attr(unit = "m", tbd_value = "payload diameter is taken from the torpedo parts, not the item")]
        pub diameter: Quantity<f64>,
    }

    /// Directed shaft power output port (connect to `Conjugated<ShaftPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPowerPort {
        #[sysml::out_item]
        pub power: ShaftPower,
    }

    /// Directed electric power output port (connect to `Conjugated<ElectricPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub power: ElectricPower,
    }

    /// Directed intake air output port (connect to `Conjugated<IntakeAirPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct IntakeAirPort {
        #[sysml::out_item]
        pub air: IntakeAir,
    }

    /// Directed torpedo transfer port (connect to `Conjugated<TorpedoPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoPort {
        #[sysml::out_item]
        pub torpedo: TorpedoRound,
    }

    /// Abstract parent of every Type VII interface.
    #[sysml::interface(abstract)]
    pub struct TypeViiChannel {}

    /// Shaft power link from a diesel engine or motor to a propeller shaft.
    #[sysml::specializes(TypeViiChannel)]
    #[sysml::interface]
    pub struct ShaftPowerLink {
        #[sysml::end]
        pub source: ShaftPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ShaftPowerPort>,
    }

    /// Electric power link from the battery bank to an electric motor.
    #[sysml::specializes(TypeViiChannel)]
    #[sysml::interface]
    pub struct ElectricPowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }

    /// Intake air link from the snorkel to the diesel engines.
    #[sysml::specializes(TypeViiChannel)]
    #[sysml::interface]
    pub struct IntakeAirLink {
        #[sysml::end]
        pub source: IntakeAirPort,
        #[sysml::end]
        pub sink: Conjugated<IntakeAirPort>,
    }

    /// Torpedo transfer link from the torpedo stowage to a torpedo tube.
    #[sysml::specializes(TypeViiChannel)]
    #[sysml::interface]
    pub struct TorpedoLoadLink {
        #[sysml::end]
        pub source: TorpedoPort,
        #[sysml::end]
        pub sink: Conjugated<TorpedoPort>,
    }
}
