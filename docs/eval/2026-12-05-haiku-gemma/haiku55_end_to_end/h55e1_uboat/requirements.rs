/// Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Snorkel-raised speed limit.
    #[sysml::requirement(id = "REQ-SNK-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.\"")]
    #[sysml::require_constraint(measured_speed <= max_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedReq {
        /// 6 kn converted to m/s (1 kn = 0.514444 m/s).
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots"
        #[sysml::attr(unit = "m/s", default = 3.0867)]
        pub max_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_speed: Quantity<f64>,
    }

    /// Snorkel-era operating speed limit (WWII Schnorkel passage).
    #[sysml::requirement(id = "REQ-SNK-002")]
    #[sysml::rationale("Source: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145): \"Speed was limited to 8 kn, lest the device snap from stress.\"")]
    #[sysml::require_constraint(measured_speed <= max_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelOperatingSpeedReq {
        /// 8 kn converted to m/s (1 kn = 0.514444 m/s).
        /// Source: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145): "Speed was limited to 8 kn, lest the device snap from stress."
        #[sysml::attr(unit = "m/s", default = 4.1156)]
        pub max_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_speed: Quantity<f64>,
    }

    /// Maximum operating depth of the boat.
    #[sysml::requirement(id = "REQ-DPT-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 11): \"The boat was capable of operating at depths of up to 230 m.\"")]
    #[sysml::require_constraint(measured_depth <= max_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct DepthReq {
        /// Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_depth: Quantity<f64>,
    }
}
