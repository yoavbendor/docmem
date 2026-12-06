/// Layer 4 (`H55f2ApolloContext`): single top-level context composing the two Apollo missions.
#[sysml::package(name = "H55f2ApolloContext", require_source)]
#[sysml::import("H55f2ApolloTypes::*")]
#[sysml::import("H55f2ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level system context: the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55f2ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11Mission,
        #[sysml::part]
        pub apollo_13: Apollo13Mission,
    }
}
