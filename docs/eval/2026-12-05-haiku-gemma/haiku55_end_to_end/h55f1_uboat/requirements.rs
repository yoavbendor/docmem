/// Layer 2 — `TypeViiUboatRequirements`: requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    #[sysml::requirement(id = "SNK-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.")]
    #[sysml::require_constraint(measured_speed <= max_speed_snorkel_raised)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedReq {
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots" (6 kn = 3.087 m/s, 1 kn = 1852/3600 m/s). Conflict noted: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145) states "Speed was limited to 8 kn"; the dedicated snorkel article is used here.
        #[sysml::attr(unit = "m/s", default = 3.087)]
        pub max_speed_snorkel_raised: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_speed: Quantity<f64>,
    }

    #[sysml::requirement(id = "DEP-REQ-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 11): The boat was capable of operating at depths of up to 230 m.")]
    #[sysml::require_constraint(measured_depth >= required_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingDepthReq {
        /// Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m." (the U-96 article gives the same 230 m; no separate class-wide limit is stated)
        #[sysml::attr(unit = "m", default = 230.0)]
        pub required_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_depth: Quantity<f64>,
    }
}
