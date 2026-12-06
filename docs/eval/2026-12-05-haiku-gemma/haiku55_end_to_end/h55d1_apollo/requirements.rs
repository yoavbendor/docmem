/// STEP 2 of 4 — Layer 2 (`H55d1ApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55d1ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Mission rule: all fuel cells must be operational before lunar orbit entry.
    #[sysml::requirement(id = "REQ-APO-001")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(required_fuel_cells <= operational_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellMissionRule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub required_fuel_cells: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub operational_fuel_cells: f64,
    }

    /// Descent engine throttle floor.
    #[sysml::requirement(id = "REQ-APO-002")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(measured_min_throttle <= min_throttle_fraction)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleRange {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(dimensionless, default = 0.10)]
        pub min_throttle_fraction: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_min_throttle: f64,
    }
}
