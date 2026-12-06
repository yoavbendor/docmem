/// STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Snorkel speed limit with the snorkel raised.
    #[sysml::requirement(id = "TYPEVII-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.")]
    #[sysml::require_constraint(measured_snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedLimitReq {
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots" (6 kn = 3.0867 m/s)
        #[sysml::attr(unit = "m/s", default = 3.0867)]
        pub max_snorkel_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_snorkel_speed: Quantity<f64>,
    }

    /// Maximum operating depth of the pressure hull.
    #[sysml::requirement(id = "TYPEVII-REQ-002")]
    #[sysml::rationale("Source: German submarine U-96 (1940) › Design (line 9): The boat was capable of operating at depths of up to 230 m.")]
    #[sysml::require_constraint(measured_operating_depth <= max_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthReq {
        /// Source: German submarine U-96 (1940) › Design (line 9): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }
}
