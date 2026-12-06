/// STEP 4 of 4 — Layer 4 (`H55e2ApolloContext`): the single top-level context composing the two missions.
#[sysml::package(name = "H55e2ApolloContext", require_source)]
#[sysml::import("H55e2ApolloTypes::*")]
#[sysml::import("H55e2ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level context: the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55e2ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11Mission,
        #[sysml::part]
        pub apollo_13: Apollo13Mission,
    }
}
