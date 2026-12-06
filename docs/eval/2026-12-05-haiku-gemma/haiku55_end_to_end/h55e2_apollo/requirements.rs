/// STEP 2 of 4 — Layer 2 (`H55e2ApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55e2ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Mission rule: all fuel cells must be operational before lunar orbit entry.
    #[sysml::requirement(id = "REQ-H55E2-001")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(min_operational_fuel_cells <= operational_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellsOperationalReq {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "Electrical power was produced by three fuel cells"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub min_operational_fuel_cells: f64,
        /// EVIDENCE: measured in a test or flight record; no default.
        #[sysml::attr(dimensionless, evidence)]
        pub operational_fuel_cells: f64,
    }

    /// Descent engine throttle ceiling (fraction of full thrust).
    #[sysml::requirement(id = "REQ-H55E2-002")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(throttle_fraction <= max_throttle_fraction)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleReq {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.60, dimensionless)]
        pub max_throttle_fraction: f64,
        /// EVIDENCE: measured in a test or flight record; no default.
        #[sysml::attr(dimensionless, evidence)]
        pub throttle_fraction: f64,
    }
}
