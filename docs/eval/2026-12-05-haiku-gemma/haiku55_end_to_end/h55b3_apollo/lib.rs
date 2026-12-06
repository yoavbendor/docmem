//! `H55b3Apollo` system model: Apollo 11 and Apollo 13 missions sharing Saturn V, CSM, LM and AGC.
//!
//! Layered structure:
//! 1. `H55b3ApolloTypes`        - power item, port and interface (the "arrows").
//! 2. `H55b3ApolloRequirements` - requirements stated in the source with provenance.
//! 3. `H55b3ApolloSubsystems`   - reusable hardware part definitions plus the abstract mission parts.
//! 4. `H55b3ApolloContext`      - ONE top-level context part composing the two missions.
//!
//! Source: Wikipedia articles "Saturn V", "Apollo command and service module", "Apollo Lunar Module",
//! "Descent propulsion system", "Apollo Guidance Computer", "Apollo 11", "Apollo 13", "Rocketdyne F-1".
//! Imperial values are converted to SI; the original lbf / lb value is given in each `///` source line.

use sysml_dsl::prelude::*;

/// Layer 1 (`H55b3ApolloTypes`): payload item, port and interface shared by the hardware.
#[sysml::package(name = "H55b3ApolloTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power item carried on the LM-to-CSM power link.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerSignal {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 30.0, unit = "V")]
        pub voltage: Quantity<f64>,
    }

    /// Directed power output port (connect to `Conjugated<PowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: PowerSignal,
    }

    /// Typed interface carrying electrical power from the LM to the CSM.
    /// Source: Apollo 13 › Investigation and response › Changes in response (line 169): "The LM was modified to make transfer of power from the LM to the CM easier."
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }
}

/// Layer 2 (`H55b3ApolloRequirements`): requirements stated in the source documents.
#[sysml::package(name = "H55b3ApolloRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Descent propulsion thrust envelope: the throttle range upper limit of 10125 lbf (45038 N).
    #[sysml::requirement(id = "APL-REQ-001")]
    #[sysml::rationale("Source: Descent propulsion system › Development (line 11): The engine could throttle between 1050 and(-) 10125 lbf")]
    #[sysml::require_constraint(measured_thrust <= max_thrust)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentEngineThrustRequirement {
        /// Source: Descent propulsion system › Development (line 11): "The engine could throttle between 1050 and(-) 10125 lbf" (10125 lbf = 45038 N)
        #[sysml::attr(default = 45038.0, unit = "N")]
        pub max_thrust: Quantity<f64>,
        /// EVIDENCE: measured thrust from a test or verification case; no default.
        #[sysml::attr(unit = "N", evidence)]
        pub measured_thrust: Quantity<f64>,
    }

    /// Service-module oxygen heater thermostatic switches shall be rated for the 65 V test voltage.
    #[sysml::requirement(id = "APL-REQ-002")]
    #[sysml::rationale("Source: Apollo 13 › Investigation and response › Review board (line 155): revised specifications issued in 1965 called for 65 volts to allow for quicker tank pressurization at KSC")]
    #[sysml::require_constraint(test_voltage <= rated_voltage)]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenHeaterSwitchRatingRequirement {
        /// Source: Apollo 13 › Investigation and response › Review board (line 155): "revised specifications issued in 1965 called for 65 volts"
        #[sysml::attr(default = 65.0, unit = "V")]
        pub test_voltage: Quantity<f64>,
        /// EVIDENCE: rated voltage of the installed thermostatic switches; no default (inspection supplies it).
        #[sysml::attr(unit = "V", evidence)]
        pub rated_voltage: Quantity<f64>,
    }
}

/// Layer 3 (`H55b3ApolloSubsystems`): reusable hardware definitions, the abstract mission, and the two missions.
#[sysml::package(name = "H55b3ApolloSubsystems")]
#[sysml::import("H55b3ApolloTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Apollo Guidance Computer (Block II flight computer; COLOSSUS on the CM, LUMINARY on the LM).
    /// Provenance: Apollo Guidance Computer › Design › Logic hardware
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer › Design › Logic hardware (line 31): "the later Block II version (used in the crewed flights) used about 2,800 ICs"
        #[sysml::attr(default = 2800.0, dimensionless)]
        pub ic_count: f64,
        /// Source: Apollo Guidance Computer › Design › Software (line 193): "The average pseudo-instruction required about 24 ms to execute."
        #[sysml::attr(default = 0.024, unit = "s")]
        pub pseudo_instruction_time: Quantity<f64>,
    }

    /// Rocketdyne F-1 booster engine (RP-1 fuel, LOX oxidizer). Provenance: Rocketdyne F-1 › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct RocketdyneF1Engine {
        /// Source: Rocketdyne F-1 › Design (line 23): "generating 1500000 lbf of thrust" (1500000 lbf = 6.672e6 N)
        #[sysml::attr(default = 6.672e6, unit = "N")]
        pub thrust: Quantity<f64>,
    }

    /// Rocketdyne J-2 engine (LH2 fuel, LOX oxidizer). Provenance: Rocketdyne J-2 › Components
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct RocketdyneJ2Engine {
        /// Per-engine thrust is not stated in the verified passages.
        #[sysml::attr(unit = "N", tbd_value = "per-engine J-2 thrust not stated in verified passages")]
        pub thrust: Quantity<f64>,
    }

    /// Abstract Saturn V stage: shared stage features. Values shown are the S-IC (first stage) values;
    /// other stages redefine them. Provenance: Saturn V › Specifications
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVStage {
        /// Source: Saturn V › Specifications (line 63): "It provided 7,500,000 lbf of thrust at sea level." (= 3.336e7 N)
        #[sysml::attr(default = 3.336e7, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "The S-IC had a dry mass of about 303000 lbs." (= 1.374e5 kg)
        #[sysml::attr(default = 1.374e5, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "When fully fueled at launch, it had a total mass of 4881000 lbs." (= 2.214e6 kg)
        #[sysml::attr(default = 2.214e6, unit = "kg")]
        pub loaded_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "The S-IC was powered by five Rocketdyne F-1 engines arrayed in a quincunx."
        #[sysml::attr(default = 5.0, dimensionless)]
        pub engine_count: f64,
    }

    /// S-IC first stage (RP-1 / LOX, five F-1 engines). Inherits the stage values from `SaturnVStage`.
    /// Provenance: Saturn V › Specifications
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVS1CStage {
        /// Representative F-1 engine (the stage carries engine_count of them).
        #[sysml::part]
        pub f1_engine: RocketdyneF1Engine,
    }

    /// S-II second stage (LH2 / LOX, five J-2 engines). Provenance: Saturn V › Specifications › S-II second stage
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVS2Stage {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The second stage accelerated the Saturn V through the upper atmosphere with 1000000 lbf of thrust in a vacuum." (= 4.448e6 N)
        #[sysml::attr(redefines = "thrust", default = 4.448e6, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (= 4.309e4 kg)
        #[sysml::attr(redefines = "dryMass", default = 4.309e4, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "when fully fueled, it weighed 1037000 lbs." (= 4.704e5 kg)
        #[sysml::attr(redefines = "loadedMass", default = 4.704e5, unit = "kg")]
        pub loaded_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "it had five Rocketdyne J-2 engines arranged similarly to the S-IC"
        #[sysml::attr(redefines = "engineCount", default = 5.0, dimensionless)]
        pub engine_count: f64,
        /// Representative J-2 engine (the stage carries engine_count of them).
        #[sysml::part]
        pub j2_engine: RocketdyneJ2Engine,
    }

    /// S-IVB third stage (LH2 / LOX, one J-2 engine). Provenance: Saturn V › Specifications › S-IVB third stage › Structure
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVS4BStage {
        /// Thrust of the S-IVB is not stated in the verified passages.
        #[sysml::attr(unit = "N", tbd_value = "S-IVB thrust not stated in verified passages")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage › Structure (line 113): "It provides the attach point for the J-2 engine"
        #[sysml::part]
        pub j2_engine: RocketdyneJ2Engine,
    }

    /// Instrument Unit: guidance and sequencing unit atop the S-IVB. Provenance: Saturn V › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVInstrumentUnit {
        /// Instrument Unit mass is not stated in the verified passages.
        #[sysml::attr(unit = "kg", tbd_value = "instrument unit mass not stated in verified passages")]
        pub mass: Quantity<f64>,
    }

    /// Saturn V launch vehicle (three stages plus the Instrument Unit). Provenance: Saturn V › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVLaunchVehicle {
        /// Source: Saturn V › Specifications (line 63): "Fully fueled, the Saturn V had a mass of 6,221,823 to 6,537,238 lb" (lower bound 6221823 lb = 2.822e6 kg)
        #[sysml::attr(default = 2.822e6, unit = "kg")]
        pub loaded_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "with a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(default = 1.4e5, unit = "kg")]
        pub leo_payload_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "could send about 43500 kg to the Moon."
        #[sysml::attr(default = 4.35e4, unit = "kg")]
        pub lunar_payload_mass: Quantity<f64>,
        #[sysml::part]
        pub s_ic: SaturnVS1CStage,
        #[sysml::part]
        pub s_ii: SaturnVS2Stage,
        #[sysml::part]
        pub s_ivb: SaturnVS4BStage,
        #[sysml::part]
        pub instrument_unit: SaturnVInstrumentUnit,
    }

    /// Service Propulsion System engine (AJ10-137). Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionEngine {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (= 9.119e4 N)
        #[sysml::attr(default = 9.119e4, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s (3,100 N·s/kg)"
        #[sysml::attr(default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Service Propulsion (SPS) engine mass: 6600 lb" (= 2.994e3 kg)
        #[sysml::attr(default = 2.994e3, unit = "kg")]
        pub engine_mass: Quantity<f64>,
    }

    /// Electrical power system: three fuel cells. Provenance: Apollo command and service module › Development history › Electrical power system
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellPowerSystem {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: f64,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" (per cell)
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub fuel_cell_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 30.0, unit = "V")]
        pub bus_voltage: Quantity<f64>,
    }

    /// Service-module spherical liquid-oxygen tank. Provenance: Apollo command and service module › Development history › Electrical power system
    #[sysml::part]
    #[sysml::satisfy(req = OxygenHeaterSwitchRatingRequirement, id = "APL-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModuleOxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (= 147.87 kg)
        #[sysml::attr(default = 147.87, unit = "kg")]
        pub oxygen_mass: Quantity<f64>,
    }

    /// Service module (SM): propulsion, electrical power and oxygen. Provenance: Apollo command and service module › Development history
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        #[sysml::part]
        pub sps: ServicePropulsionEngine,
        #[sysml::part]
        pub fuel_cells: FuelCellPowerSystem,
        #[sysml::part]
        pub o2_tank_1: ServiceModuleOxygenTank,
        #[sysml::part]
        pub o2_tank_2: ServiceModuleOxygenTank,
    }

    /// Command module (CM): crew cabin hosting the guidance computer. Provenance: Apollo command and service module › Development history
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Command and service module (CSM). Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (= 2.452e4 kg)
        #[sysml::attr(default = 2.452e4, unit = "kg")]
        pub mass: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
    }

    /// Descent propulsion system (LMDE, TRW VTR-10): throttleable hypergolic engine. Provenance: Descent propulsion system › Development
    #[sysml::part]
    #[sysml::satisfy(req = DescentEngineThrustRequirement, id = "APL-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust" (= 4.504e4 N)
        #[sysml::attr(default = 4.504e4, unit = "N")]
        pub max_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s (3,050 N×s/kg)"
        #[sysml::attr(default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Descent propulsion system › Development (line 11): "It weighed 394 lb" (= 178.7 kg)
        #[sysml::attr(default = 178.7, unit = "kg")]
        pub engine_mass: Quantity<f64>,
    }

    /// LM descent stage: landing propulsion and hypergolic propellant tanks. Provenance: Apollo Lunar Module › Specifications › Descent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModuleDescentStage {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "Mass including propellant: 22,783 lb" (= 1.033e4 kg)
        #[sysml::attr(default = 1.033e4, unit = "kg")]
        pub mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb stored in four 67.3 ft3 propellant tanks" (= 8.165e3 kg)
        #[sysml::attr(default = 8.165e3, unit = "kg")]
        pub dps_propellant_mass: Quantity<f64>,
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
    }

    /// LM ascent stage: crew cabin and ascent propulsion. Provenance: Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModuleAscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, dry: 4740 lb" (= 2.150e3 kg)
        #[sysml::attr(default = 2.150e3, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, gross: 10300 lb" (= 4.672e3 kg)
        #[sysml::attr(default = 4.672e3, unit = "kg")]
        pub gross_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (= 1.557e4 N)
        #[sysml::attr(default = 1.557e4, unit = "N")]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
    }

    /// Apollo Lunar Module (LM): descent stage, ascent stage, guidance computer, and power output to the CSM.
    /// Provenance: Apollo Lunar Module › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "stored in amounts sufficient for a lunar surface stay of 48 hours initially" (= 172800 s)
        #[sysml::attr(default = 172800.0, unit = "s")]
        pub design_surface_stay: Quantity<f64>,
        #[sysml::port]
        pub power_out: PowerPort,
        #[sysml::part]
        pub descent_stage: LunarModuleDescentStage,
        #[sysml::part]
        pub ascent_stage: LunarModuleAscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Abstract Apollo mission: the hardware shared by Apollo 11 and Apollo 13.
    /// Provenance: Apollo 11 (line 3)
    #[sysml::part(abstract)]
    #[sysml::connect(
        interface = PowerLink,
        name = "lmToCsmPower",
        from = lm.power_out,
        to = csm.power_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloMission {
        /// Source: Apollo 11 (line 3): "The mission was crewed by Commander Neil Armstrong, Command Module Pilot Michael Collins" (crew of three)
        #[sysml::attr(default = 3.0, dimensionless)]
        pub crew_count: f64,
        #[sysml::part]
        pub saturn_v: SaturnVLaunchVehicle,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Apollo 11 mission (Eagle landing, Columbia in lunar orbit). Provenance: Apollo 11 › Mission › Landing (line 167)
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {
        /// Source: Apollo 11 › Mission › Landing (line 167): "the lunar module had landed safely on the Moon with 216 lb of usable fuel remaining." (= 97.98 kg)
        #[sysml::attr(default = 97.98, unit = "kg")]
        pub landing_propellant_remaining: Quantity<f64>,
    }

    /// Apollo 13 mission (aborted lunar landing after the service module oxygen tank failure). Provenance: Apollo 13 (line 3)
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {
        /// Source: Apollo 13 › Investigation and response › Review board (line 155): "over the next 130 minutes, entirely depleting the SM's oxygen supply" (= 7800 s)
        #[sysml::attr(default = 7800.0, unit = "s")]
        pub oxygen_depletion_time: Quantity<f64>,
        /// Source: Apollo 13 (line 3): "vented the contents of both of the SM's oxygen tanks to space"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub failed_oxygen_tank_count: f64,
    }
}

/// Layer 4 (`H55b3ApolloContext`): the single top-level context composing the two missions.
#[sysml::package(name = "H55b3ApolloContext")]
#[sysml::import("H55b3ApolloTypes::*")]
#[sysml::import("H55b3ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level Apollo system context: the Apollo 11 and Apollo 13 missions.
    /// Provenance: Apollo 11 (line 3); Apollo 13 (line 3)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55b3ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11Mission,
        #[sysml::part]
        pub apollo_13: Apollo13Mission,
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
        assert!(sysml.contains("package H55b3ApolloContext"));

        let audit = audit_model_with_stdlib("h55b3_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55b3_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55b3_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn source_requirements_are_emitted_and_satisfied() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'APL-REQ-001'> DescentEngineThrustRequirement"));
        assert!(sysml.contains("requirement def <'APL-REQ-002'> OxygenHeaterSwitchRatingRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn unstated_values_are_tbds_not_numbers() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "expected TBD entries for values the sources do not give");
    }
}
