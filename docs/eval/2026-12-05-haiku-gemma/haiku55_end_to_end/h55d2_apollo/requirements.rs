/// STEP 2 of 4 — Layer 2 (`H55d2ApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55d2ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    #[sysml::requirement(id = "APOLLO-REQ-001")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 101): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(failed_fuel_cells <= max_failed_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellsOperationalReq {
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 101): "Mission rules forbade entering lunar orbit unless all fuel cells were operational" (all cells operational means zero failed)
        #[sysml::attr(dimensionless, default = 0.0)]
        pub max_failed_fuel_cells: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub failed_fuel_cells: f64,
    }

    #[sysml::requirement(id = "APOLLO-REQ-002")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(measured_throttle_fraction <= max_throttle_fraction)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleRangeReq {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust" (upper bound 60% = 0.6 of full thrust)
        #[sysml::attr(dimensionless, default = 0.6)]
        pub max_throttle_fraction: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_throttle_fraction: f64,
    }
}
