/// STEP 1 of 4 — Layer 1 (`H55d2ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55d2ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power flow carried over the service-module to command-module bus.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerFlow {
        #[sysml::attr(unit = "W", tbd_value = "no single bus power value is stated; the power is per fuel cell (see FuelCell)")]
        pub power: Quantity<f64>,
    }

    /// Directed electrical power output port (connect to `Conjugated<PowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub flow: PowerFlow,
    }

    /// Typed interface carrying electrical power.
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }
}
