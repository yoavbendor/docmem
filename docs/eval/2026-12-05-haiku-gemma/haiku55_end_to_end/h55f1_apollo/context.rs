/// Layer 4 (`H55f1ApolloContext`): the single top-level context composing the two mission instances.
#[sysml::package(name = "H55f1ApolloContext", require_source)]
#[sysml::import("H55f1ApolloTypes::*")]
#[sysml::import("H55f1ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level system context: Apollo 11 and Apollo 13 mission instances.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55f1ApolloSystem {
        #[sysml::part]
        pub apollo11: Apollo11,
        #[sysml::part]
        pub apollo13: Apollo13,
    }
}
