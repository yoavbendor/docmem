/// STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Pressure-hull operating depth requirement.
    #[sysml::requirement(id = "TVII-REQ-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 13): capable of operating at depths of up to 230 m")]
    #[sysml::require_constraint(required_operating_depth <= measured_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiDepthReq {
        /// Source: German submarine U-96 (1940) › Design (line 11): "capable of operating at depths of up to 230 m"
        #[sysml::attr(unit = "m", default = 230.0)]
        pub required_operating_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }

    /// Snorkel speed limit stated in the WWII U-boat developments article (differs from the six-knot figure below; both kept).
    #[sysml::requirement(id = "TVII-REQ-003")]
    #[sysml::rationale("Source: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145): Speed was limited to 8 kn, lest the device snap from stress.")]
    #[sysml::require_constraint(measured_alt_snorkel_speed <= max_snorkel_speed_alt)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedAltReq {
        /// Source: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145): "Speed was limited to 8 kn" (8 kn x 0.514444 m/s per kn)
        #[sysml::attr(unit = "m/s", default = 4.11555)]
        pub max_snorkel_speed_alt: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_alt_snorkel_speed: Quantity<f64>,
    }

    /// Snorkel-raised speed limit requirement.
    #[sysml::requirement(id = "TVII-REQ-002")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 31): U-boats with their snorkels raised were limited to six knots")]
    #[sysml::require_constraint(measured_snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedReq {
        /// Source: Submarine snorkel › Operational limitations (line 31): "U-boats with their snorkels raised were limited to six knots" (6 kn x 0.514444 m/s per kn)
        #[sysml::attr(unit = "m/s", default = 3.08666)]
        pub max_snorkel_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_snorkel_speed: Quantity<f64>,
    }
}
