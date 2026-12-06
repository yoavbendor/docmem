//! `H55c2Apollo` model: Apollo 11 and Apollo 13 missions sharing Saturn V, CSM, LM and AGC hardware.
//! Layers: types -> requirements -> subsystems (reusable hardware) -> context (missions).

use sysml_dsl::prelude::*;

/// Layer 1: items, ports and the power interface.
#[sysml::package(name = "H55c2ApolloTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power carried on a bus.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPowerBus {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): bus voltage for the SM-to-CM link is not stated in the sources.
        #[sysml::attr(unit = "V", tbd_value = "SM-to-CM bus voltage not stated in the sources")]
        pub nominal_voltage: Quantity<f64>,
    }

    /// Directed power output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub bus: ElectricalPowerBus,
    }

    /// Typed power interface from the service module to the command module.
    #[sysml::interface]
    pub struct PowerInterface {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }
}

/// Layer 2: requirements with document provenance.
#[sysml::package(name = "H55c2ApolloRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Descent propulsion must take the vehicle to the stated descent orbit.
    #[sysml::requirement(id = "APOLLO-LM-REQ-001")]
    #[sysml::rationale("Source: Descent propulsion system › Requirements (line 7): 'with a pericynthion of 50000 ft'")]
    #[sysml::require_constraint(measured_pericynthion_altitude <= pericynthion_altitude_target)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPericynthionRequirement {
        /// Source: Descent propulsion system › Requirements (line 7): "with a pericynthion of 50000 ft" (50000 ft = 15240 m).
        #[sysml::attr(unit = "m", default = 15240.0)]
        pub pericynthion_altitude_target: Quantity<f64>,
        /// EVIDENCE: no default; a verification case supplies it.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_pericynthion_altitude: Quantity<f64>,
    }
}

/// Layer 3: reusable hardware part definitions.
#[sysml::package(name = "H55c2ApolloSubsystems")]
#[sysml::import("H55c2ApolloTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Rocketdyne F-1 › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Source: Rocketdyne F-1 › Design (line 17): "generating 1500000 lbf of thrust" (converted to N).
        #[sysml::attr(default = 6672332.4, unit = "N")]
        pub sea_level_thrust: Quantity<f64>,
    }

    /// Provenance: Rocketdyne J-2
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 (line 7): "each engine producing 1033.1 kN of thrust in vacuum".
        #[sysml::attr(default = 1033100.0, unit = "N")]
        pub vacuum_thrust: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-IC first stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "It provided 7,500,000 lbf of thrust at sea level." (converted to N).
        #[sysml::attr(default = 33361662.0, unit = "N")]
        pub sea_level_thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The S-IC had a dry mass of about 303000 lbs." (converted to kg).
        #[sysml::attr(default = 137438.85, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The S-IC was powered by five Rocketdyne F-1 engines".
        #[sysml::attr(default = 5.0, dimensionless)]
        pub f1_engine_count: f64,
        #[sysml::part]
        pub f1_engine: F1Engine,
    }

    /// Provenance: Saturn V › Specifications › S-II second stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "with 1000000 lbf of thrust in a vacuum" (converted to N).
        #[sysml::attr(default = 4448221.6, unit = "N")]
        pub vacuum_thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (converted to kg).
        #[sysml::attr(default = 43091.28, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "it had five Rocketdyne J-2 engines".
        #[sysml::attr(default = 5.0, dimensionless)]
        pub j2_engine_count: f64,
        #[sysml::part]
        pub j2_engine: J2Engine,
    }

    /// Provenance: Saturn V › Specifications › S-IVB third stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "Its single J-2 engine produced 225000 lbf of thrust." (converted to N).
        #[sysml::attr(default = 1000849.9, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "The S-IVB had a burn time of 165 seconds the first burn".
        #[sysml::attr(default = 165.0, unit = "s")]
        pub first_burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "The S-IVB had a dry mass of about 33600 lbs" (converted to kg).
        #[sysml::attr(default = 15240.70, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::part]
        pub j2_engine: J2Engine,
    }

    /// Provenance: Saturn V › Specifications (Instrument Unit carries the LVDC)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {}

    /// Provenance: Saturn V › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        #[sysml::part]
        pub s_ic_stage: SIcStage,
        #[sysml::part]
        pub s_ii_stage: SIiStage,
        #[sysml::part]
        pub s_ivb_stage: SIvbStage,
        #[sysml::part]
        pub instrument_unit: InstrumentUnit,
    }

    /// Provenance: Apollo Guidance Computer (line 3)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory".
        #[sysml::attr(default = 2048.0, dimensionless)]
        pub erasable_memory_count: f64,
        /// Source: Apollo Guidance Computer (line 3): "36,864 words of read-only core rope memory".
        #[sysml::attr(default = 36864.0, dimensionless)]
        pub rope_memory_count: f64,
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock."
        #[sysml::attr(default = 2048000.0, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (converted to N).
        #[sysml::attr(default = 91188.54, unit = "N")]
        pub sps_thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s".
        #[sysml::attr(default = 314.0, unit = "s")]
        pub sps_specific_impulse: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "Electrical power was produced by three fuel cells".
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: f64,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W).
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub fuel_cell_rated_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks".
        #[sysml::attr(default = 2.0, dimensionless)]
        pub oxygen_tank_count: f64,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (converted to kg).
        #[sysml::attr(default = 147.87, unit = "kg")]
        pub oxygen_mass_per_tank: Quantity<f64>,
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Provenance: Apollo command and service module › Development history
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Provenance: Apollo command and service module › Development history
    #[sysml::part]
    #[sysml::connect(
        interface = PowerInterface,
        name = "smPowerToCm",
        from = service_module.power_out,
        to = command_module.power_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Descent stage (line 149)
    #[sysml::part]
    #[sysml::satisfy(req = DescentPericynthionRequirement, id = "APOLLO-LM-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (converted to N).
        #[sysml::attr(default = 45038.24, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s".
        #[sysml::attr(default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Descent stage (line 149)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (converted to kg).
        #[sysml::attr(default = 8164.66, unit = "kg")]
        pub dps_propellant_mass: Quantity<f64>,
        #[sysml::part]
        pub descent_propulsion: DescentPropulsionSystem,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage (line 85)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (converted to N).
        #[sysml::attr(default = 15568.78, unit = "N")]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (converted to kg).
        #[sysml::attr(default = 2352.78, unit = "kg")]
        pub aps_propellant_mass: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage (line 85)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2".
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }
}

/// Layer 4: mission parts (reusing the hardware) and the single top-level context.
#[sysml::package(name = "H55c2ApolloContext")]
#[sysml::import("H55c2ApolloTypes::*")]
#[sysml::import("H55c2ApolloSubsystems::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Abstract mission: the shared Saturn V, CSM and LM composition.
    /// Provenance: Apollo 11 and Apollo 13 missions (shared hardware).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloMission {
        /// Source: Apollo 11 › Mission › Columbia in lunar orbit (line 233): "this venture has been structured for three men". Apollo 13 crew is also three.
        #[sysml::attr(default = 3.0, dimensionless)]
        pub crew_count: f64,
        #[sysml::part]
        pub saturn_v: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Provenance: Apollo 11 › Mission
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11 {
        /// Source: Apollo 11 › Mission › Landing (line 171): "the lunar module had landed safely on the Moon with 216 lb of usable fuel remaining" (converted to kg).
        #[sysml::attr(default = 97.976, unit = "kg")]
        pub landing_fuel_remaining: Quantity<f64>,
    }

    /// Provenance: Apollo 13 › Flight of Apollo 13
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13 {
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): "The accident happened at 55:54:53" (mission elapsed 55 h 54 min 53 s = 201293 s). Service module oxygen tank rupture.
        #[sysml::attr(default = 201293.0, unit = "s")]
        pub oxygen_tank_rupture_time: Quantity<f64>,
    }

    /// Top-level context composing the two missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloProgramContext {
        #[sysml::part]
        pub apollo11: Apollo11,
        #[sysml::part]
        pub apollo13: Apollo13,
    }
}

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules (in layer
/// order) into one `sysml_ir::Model`.
pub fn build_model() -> Model {
    let mut packages = sysml_std::std_packages();
    packages.extend([
        types::sysml_package(),
        requirements::sysml_package(),
        subsystems::sysml_package(),
        context::sysml_package(),
    ]);
    Model::new(packages)
}

#[cfg(test)]
mod tests {
    use super::*;
    use sysml_emit::{audit_model_with_stdlib, emit_model, lint_model};

    #[test]
    fn model_emits_and_audits_zero_errors_zero_warnings() {
        let model = build_model();
        let sysml = emit_model(&model);
        assert!(sysml.contains("package H55c2ApolloContext"));

        let audit = audit_model_with_stdlib("h55c2_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55c2_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55c2_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn descent_requirement_is_satisfied_by_dps() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'APOLLO-LM-REQ-001'> DescentPericynthionRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn open_gaps_are_tbds_not_numbers() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "{tbds:#?}");
    }
}
