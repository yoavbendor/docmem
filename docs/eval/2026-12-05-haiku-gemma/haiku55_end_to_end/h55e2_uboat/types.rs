/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power item exchanged between battery and electric motor.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerItem {
        #[sysml::attr(unit = "W", tbd_value = "KB gives no electrical power rating for the Type VII battery-motor link")]
        pub power: Quantity<f64>,
    }

    /// Torpedo payload loaded from stowage into a tube.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoRoundItem {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "Diameter: 533.4 mm"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
    }

    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub power: ElectricPowerItem,
    }

    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoLoadPort {
        #[sysml::out_item]
        pub round: TorpedoRoundItem,
    }

    #[sysml::interface]
    pub struct ElectricPowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }

    #[sysml::interface]
    pub struct TorpedoLoadLink {
        #[sysml::end]
        pub source: TorpedoLoadPort,
        #[sysml::end]
        pub sink: Conjugated<TorpedoLoadPort>,
    }
}
