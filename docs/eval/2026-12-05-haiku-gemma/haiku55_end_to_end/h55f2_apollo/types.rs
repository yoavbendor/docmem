/// Layer 1 (`H55f2ApolloTypes`): payloads, ports and interfaces shared by the Saturn V, CSM, LM and AGC.
#[sysml::package(name = "H55f2ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Abstract parent of every Apollo interface in this model.
    #[sysml::interface(abstract)]
    pub struct ApolloChannel {}

    /// Electrical power carried across the CSM umbilical.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        #[sysml::attr(unit = "W", tbd_value = "umbilical power level not stated in the verified sources")]
        pub power: Quantity<f64>,
    }

    /// Stage separation event passed between Saturn V stages.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StageSeparation {
        #[sysml::attr(unit = "s", tbd_value = "separation sequence timing not stated in the verified sources")]
        pub separation_time: Quantity<f64>,
    }

    /// Contact event at the CSM/LM docking port.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DockingContact {
        #[sysml::attr(unit = "m/s", tbd_value = "docking closing speed not stated in the verified sources")]
        pub closing_speed: Quantity<f64>,
    }

    /// Directed power port (connect to `Conjugated<PowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Directed stage port (connect to `Conjugated<StagePort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StagePort {
        #[sysml::out_item]
        pub separation: StageSeparation,
    }

    /// Directed docking port (connect to `Conjugated<DockingPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DockingPort {
        #[sysml::out_item]
        pub contact: DockingContact,
    }

    /// Umbilical carrying electrical power from the service module to the command module.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct UmbilicalPowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// Stage-to-stage link of the Saturn V.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct StageLink {
        #[sysml::end]
        pub source: StagePort,
        #[sysml::end]
        pub sink: Conjugated<StagePort>,
    }

    /// CSM-to-LM docking link.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct DockingLink {
        #[sysml::end]
        pub source: DockingPort,
        #[sysml::end]
        pub sink: Conjugated<DockingPort>,
    }
}
