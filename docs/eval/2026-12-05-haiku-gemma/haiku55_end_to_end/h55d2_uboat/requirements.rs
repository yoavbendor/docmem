/// STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Snorkel speed limit with the snorkel raised.
    #[sysml::requirement(id = "REQ-SNK-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): 'U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.'")]
    #[sysml::require_constraint(measured_snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedLimitReq {
        // 6 kn x 0.514444 m/s per kn = 3.087 m/s
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots"
        #[sysml::attr(unit = "m/s", default = 3.087)]
        pub max_snorkel_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_snorkel_speed: Quantity<f64>,
    }

    /// Operating depth of the boat (class-level limit not stated for the whole class).
    #[sysml::requirement(id = "REQ-DEP-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 11): 'The boat was capable of operating at depths of up to 230 m.'")]
    #[sysml::tbd(
        reason = "class-level depth limit not stated; U-47 and U-96 articles each give 230 m for their own boat",
        resolve_by = "preliminary"
    )]
    #[sysml::require_constraint(measured_operating_depth <= max_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthReq {
        #[sysml::attr(unit = "m", tbd_value = "class-level depth limit not stated in any passage")]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }
}
