/// STEP 1 of 4 — Layer 1 (`H55e2ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55e2ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Command payload sent from the guidance computer to an engine controller.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandSignal {
        // TBD: the payload is a modeling placeholder for the guidance-to-engine command;
        // the sources give no setpoint value or unit for it.
        #[sysml::attr(unit = "N", tbd_value = "no throttle setpoint value in the sources")]
        pub thrust_setpoint: Quantity<f64>,
    }

    /// Directed command output port (connect to `Conjugated<CommandPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandPort {
        #[sysml::out_item]
        pub command: CommandSignal,
    }

    /// Typed interface carrying commands.
    #[sysml::interface]
    pub struct CommandLink {
        #[sysml::end]
        pub source: CommandPort,
        #[sysml::end]
        pub sink: Conjugated<CommandPort>,
    }
}
