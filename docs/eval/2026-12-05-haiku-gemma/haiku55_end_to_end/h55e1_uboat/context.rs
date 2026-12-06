/// Layer 4 (`TypeViiUboatContext`): the single top-level context composing the two boat instances.
#[sysml::package(name = "TypeViiUboatContext", require_source)]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level Type VII context: the modeled boat instances.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub u47: U47,
        #[sysml::part]
        pub u96: U96,
    }
}
