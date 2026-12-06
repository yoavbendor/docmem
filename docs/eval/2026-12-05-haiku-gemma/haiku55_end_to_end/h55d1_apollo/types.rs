/// STEP 1 of 4 — Layer 1 (`H55d1ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55d1ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Engine command payload sent from the Apollo Guidance Computer to a propulsion engine.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct EngineCommand {
        #[sysml::attr(unit = "N", tbd_value = "no commanded thrust setpoint stated in sources")]
        pub commanded_thrust: Quantity<f64>,
    }

    /// Engine status payload sent from a propulsion engine back to the guidance computer.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct EngineStatus {
        #[sysml::attr(unit = "N", tbd_value = "no measured thrust stated in sources")]
        pub measured_thrust: Quantity<f64>,
    }

    /// Directed command output port (connect to `Conjugated<EngineCommandPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct EngineCommandPort {
        #[sysml::out_item]
        pub command: EngineCommand,
    }

    /// Directed status output port (connect to `Conjugated<EngineStatusPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct EngineStatusPort {
        #[sysml::out_item]
        pub status: EngineStatus,
    }

    /// Typed interface carrying engine commands.
    #[sysml::interface]
    pub struct EngineCommandLink {
        #[sysml::end]
        pub source: EngineCommandPort,
        #[sysml::end]
        pub sink: Conjugated<EngineCommandPort>,
    }

    /// Typed interface carrying engine status feedback.
    #[sysml::interface]
    pub struct EngineStatusLink {
        #[sysml::end]
        pub source: EngineStatusPort,
        #[sysml::end]
        pub sink: Conjugated<EngineStatusPort>,
    }
}
