/// Layer 2 (`H55f2ApolloRequirements`): requirements stated in the Apollo 11 / Apollo 13 sources.
#[sysml::package(name = "H55f2ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// LM consumables sized for a lunar surface stay.
    #[sysml::requirement(id = "APOLLO-REQ-001")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): stored in amounts sufficient for a lunar surface stay of 48 hours initially")]
    #[sysml::require_constraint(min_surface_stay <= measured_surface_stay)]
    #[derive(Debug, Clone, Copy)]
    pub struct LmSurfaceStayReq {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "sufficient for a lunar surface stay of 48 hours initially" (48 h = 172800 s)
        #[sysml::attr(unit = "s", default = 172800.0)]
        pub min_surface_stay: Quantity<f64>,
        #[sysml::attr(unit = "s", evidence)]
        pub measured_surface_stay: Quantity<f64>,
    }

    /// Oxygen tank operation kept above half capacity.
    #[sysml::requirement(id = "APOLLO-REQ-002")]
    #[sysml::rationale("Source: Apollo command and service module › Development history › Electrical power system (line 237): a third oxygen tank was added to obviate operation below 50% tank capacity")]
    #[sysml::require_constraint(min_o2_tank_fraction <= measured_o2_tank_fraction)]
    #[derive(Debug, Clone, Copy)]
    pub struct O2TankFractionReq {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "to obviate operation below 50% tank capacity"
        #[sysml::attr(dimensionless, default = 0.5)]
        pub min_o2_tank_fraction: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_o2_tank_fraction: Quantity<f64>,
    }

    /// Fuel cells that must work before the spacecraft enters lunar orbit (Apollo 13 mission rules).
    #[sysml::requirement(id = "APOLLO-REQ-003")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 101): Mission rules forbade entering lunar orbit unless all fuel cells were operational.")]
    #[sysml::require_constraint(min_operational_fuel_cells <= measured_operational_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellsOperationalReq {
        /// (all fuel cells = the three fuel cells of the CSM electrical system)
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub min_operational_fuel_cells: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_operational_fuel_cells: Quantity<f64>,
    }
}
