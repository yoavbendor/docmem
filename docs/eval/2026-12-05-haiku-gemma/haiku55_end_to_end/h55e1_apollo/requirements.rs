/// STEP 2 of 4 — Layer 2 (`H55e1ApolloRequirements`): requirements with explicit document provenance.
/// Edit THIS module second, then run `cargo test` before moving to STEP 3.
#[sysml::package(name = "H55e1ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Descent engine throttle ceiling stated for the LM descent propulsion system.
    #[sysml::requirement(id = "REQ-DPS-001")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(measured_max_throttle <= max_throttle)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleRequirement {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.60, dimensionless)]
        pub max_throttle: Quantity<f64>,
        /// EVIDENCE: measured by a test; no default.
        #[sysml::attr(dimensionless, evidence)]
        pub measured_max_throttle: Quantity<f64>,
    }

    /// LM consumables sufficient for a lunar surface stay.
    #[sysml::requirement(id = "REQ-LM-001")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): \"sufficient for a lunar surface stay of 48 hours initially\"")]
    #[sysml::require_constraint(required_surface_stay <= supported_surface_stay)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarSurfaceStayRequirement {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "sufficient for a lunar surface stay of 48 hours initially" (48 h = 172800 s)
        #[sysml::attr(default = 172800.0, unit = "s")]
        pub required_surface_stay: Quantity<f64>,
        /// EVIDENCE: supported stay from the consumables budget; no default.
        #[sysml::attr(unit = "s", evidence)]
        pub supported_surface_stay: Quantity<f64>,
    }
}
