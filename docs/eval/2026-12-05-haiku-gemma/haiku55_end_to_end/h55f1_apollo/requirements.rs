/// Layer 2 (`H55f1ApolloRequirements`): requirements stated in the sources.
#[sysml::package(name = "H55f1ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Mission rule: all fuel cells operational before lunar orbit entry.
    #[sysml::requirement(id = "REQ-CSM-EPS-001")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(min_operational_fuel_cells <= operational_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellOperationalReq {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub min_operational_fuel_cells: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub operational_fuel_cells: Quantity<f64>,
    }

    /// J-2 restart limit for the S-IVB third stage.
    #[sysml::requirement(id = "REQ-J2-RESTART-001")]
    #[sysml::rationale("Source: Rocketdyne J-2 (line 3): \"Unlike most liquid-fueled rocket engines in service at the time, the J-2 was designed to be restarted once after shutdown when flown on the Saturn V S-IVB third stage.\"")]
    #[sysml::require_constraint(restart_count <= max_restarts)]
    #[derive(Debug, Clone, Copy)]
    pub struct J2RestartReq {
        /// Source: Rocketdyne J-2 (line 3): "the J-2 was designed to be restarted once after shutdown"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub max_restarts: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub restart_count: Quantity<f64>,
    }

    /// Descent engine throttle limit (throttle is a fraction of full thrust).
    #[sysml::requirement(id = "REQ-DPS-THROTTLE-001")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(commanded_throttle <= max_throttle)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleReq {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" (60% as fraction)
        #[sysml::attr(default = 0.60, dimensionless)]
        pub max_throttle: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub commanded_throttle: Quantity<f64>,
    }
}
