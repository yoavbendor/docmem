/// STEP 1 of 4 — Layer 1 (`H55e1ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
/// Edit THIS module first, then run `cargo test` before moving to STEP 2.
#[sysml::package(name = "H55e1ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Command payload sent from the Apollo Guidance Computer to a propulsion or sequencing unit.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandSignal {
        #[sysml::attr(dimensionless, tbd_value = "skeleton: command payload content not stated in sources")]
        pub setpoint: Quantity<f64>,
    }

    /// Status payload returned from a unit to the Apollo Guidance Computer.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StatusSignal {
        #[sysml::attr(dimensionless, tbd_value = "skeleton: status payload content not stated in sources")]
        pub measured: Quantity<f64>,
    }

    /// Directed command output port (connect to `Conjugated<CommandPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandPort {
        #[sysml::out_item]
        pub command: CommandSignal,
    }

    /// Directed status output port (connect to `Conjugated<StatusPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StatusPort {
        #[sysml::out_item]
        pub status: StatusSignal,
    }

    /// Typed interface carrying commands.
    #[sysml::interface]
    pub struct CommandLink {
        #[sysml::end]
        pub source: CommandPort,
        #[sysml::end]
        pub sink: Conjugated<CommandPort>,
    }

    /// Typed interface carrying status feedback.
    #[sysml::interface]
    pub struct StatusLink {
        #[sysml::end]
        pub source: StatusPort,
        #[sysml::end]
        pub sink: Conjugated<StatusPort>,
    }
}
