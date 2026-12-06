/// STEP 4 of 4 — Layer 4 (`H55d1ApolloContext`): the single top-level context composing the two missions.
#[sysml::package(name = "H55d1ApolloContext", require_source)]
#[sysml::import("H55d1ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level system context: the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55d1ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11,
        #[sysml::part]
        pub apollo_13: Apollo13,
    }
}
