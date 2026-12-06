/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power delivered from a battery to an electric motor.
    /// Provenance: Type VII submarine › Design (line 11)
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        #[sysml::attr(unit = "W", tbd_value = "no single electrical power level for the battery-to-motor link is stated in the KB")]
        pub power: Quantity<f64>,
    }

    /// Engine intake air carried from the snorkel head to the diesel engines.
    /// Provenance: Submarine snorkel › History (line 11)
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirSupply {
        #[sysml::attr(unit = "Pa", tbd_value = "intake pressure not stated in KB (only partial vacuums are described)")]
        pub pressure: Quantity<f64>,
    }

    /// Electrical power port (battery out, motor in).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPowerPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Snorkel air port (snorkel out, diesel intake in).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct SnorkelAirPort {
        #[sysml::out_item]
        pub air: AirSupply,
    }

    /// Electrical link from battery to motor.
    #[sysml::interface]
    pub struct ElectricalPowerLink {
        #[sysml::end]
        pub source: ElectricalPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricalPowerPort>,
    }

    /// Air link from snorkel to diesel engines.
    #[sysml::interface]
    pub struct SnorkelAirLink {
        #[sysml::end]
        pub source: SnorkelAirPort,
        #[sysml::end]
        pub sink: Conjugated<SnorkelAirPort>,
    }
}
