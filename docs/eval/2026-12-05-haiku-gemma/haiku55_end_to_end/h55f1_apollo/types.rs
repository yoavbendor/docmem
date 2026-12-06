/// Layer 1 (`H55f1ApolloTypes`): payloads, ports and interfaces shared by the Saturn V, CSM, LM and AGC.
#[sysml::package(name = "H55f1ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Sequencing command sent from the Instrument Unit (LVDC) to a stage.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct SequenceCommand {
        #[sysml::attr(dimensionless, tbd_value = "no sequence payload value is stated in the verified sources")]
        pub sequence_index: Quantity<f64>,
    }

    /// Electrical power delivered from the service module to the command module.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        #[sysml::attr(unit = "W", tbd_value = "no bus power value is stated in the verified sources")]
        pub power: Quantity<f64>,
    }

    /// Directed sequencing command output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandPort {
        #[sysml::out_item]
        pub command: SequenceCommand,
    }

    /// Directed electrical power output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Typed interface carrying sequencing commands.
    #[sysml::interface]
    pub struct CommandLink {
        #[sysml::end]
        pub source: CommandPort,
        #[sysml::end]
        pub sink: Conjugated<CommandPort>,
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
