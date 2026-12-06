/// STEP 4 of 4 — Layer 4 (`H55d2ApolloContext`): the single top-level context composing the two missions.
#[sysml::package(name = "H55d2ApolloContext", require_source)]
#[sysml::import("H55d2ApolloTypes::*")]
#[sysml::import("H55d2ApolloSubsystems::*")]
#[sysml::import("H55d2ApolloRequirements::*")]
pub mod context {
    use super::requirements::*;
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level system context: the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[sysml::satisfy(req = FuelCellsOperationalReq, id = "APOLLO-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct H55d2ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11Mission,
        #[sysml::part]
        pub apollo_13: Apollo13Mission,
    }
}
