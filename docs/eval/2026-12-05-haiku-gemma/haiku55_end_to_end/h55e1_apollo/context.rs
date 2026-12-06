/// STEP 4 of 4 — Layer 4 (`H55e1ApolloContext`): the single top-level context composing and wiring
/// the subsystems. Finish here, then run `cargo test` + emit + `rsysdsl audit` + `rsysdsl lint`.
#[sysml::package(name = "H55e1ApolloContext", require_source)]
#[sysml::import("H55e1ApolloTypes::*")]
#[sysml::import("H55e1ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level system context: composes the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55e1ApolloSystem {
        #[sysml::part]
        pub apollo11: Apollo11,
        #[sysml::part]
        pub apollo13: Apollo13,
    }
}
