//! `H55b2Apollo` system model: Apollo 11 and Apollo 13 missions sharing Saturn V, CSM, LM and AGC.
//!
//! Layers (a package may only use elements from packages listed above it):
//! 1. `H55b2ApolloTypes`        - no ports/items: no verified interface specification was read from the KB.
//! 2. `H55b2ApolloRequirements` - requirements with document provenance.
//! 3. `H55b2ApolloSubsystems`   - reusable hardware part definitions and the two mission parts.
//! 4. `H55b2ApolloContext`      - ONE top-level context part composing the two missions.
//!
//! Units: SI only. Original non-SI values are noted in `///` comments (lbf, lb, ft, nmi).
//! Conversions used: 1 lbf = 4.4482216 N, 1 lb = 0.45359237 kg.

use sysml_dsl::prelude::*;

/// Layer 1 (`H55b2ApolloTypes`): no payload items, ports or interfaces are modeled.
#[sysml::package(name = "H55b2ApolloTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {}

/// Layer 2 (`H55b2ApolloRequirements`): requirements stated in the source corpus.
#[sysml::package(name = "H55b2ApolloRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Descent propulsion system maximum thrust: 10125 lbf (45038.2 N).
    #[sysml::requirement(id = "APOLLO-REQ-001")]
    #[sysml::rationale("Source: Descent propulsion system › Requirements (line 7): 'a gimballed pressure-fed ablative cooled engine that was capable of being throttled.' Throttle range: 'The engine could throttle between 1050 and(-) 10125 lbf' (Descent propulsion system (line 3)).")]
    #[sysml::require_constraint(measured_thrust <= max_thrust)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleRequirement {
        /// Source: Descent propulsion system (line 3): "The engine could throttle between 1050 and(-) 10125 lbf" (10125 lbf = 45038.2 N)
        #[sysml::attr(default = 45038.2, unit = "N")]
        pub max_thrust: Quantity<f64>,
        /// EVIDENCE: measured by a test case, no default.
        #[sysml::attr(unit = "N", evidence)]
        pub measured_thrust: Quantity<f64>,
    }

    /// LM powered descent includes hover time above the lunar surface to select the landing site.
    #[sysml::requirement(id = "APOLLO-REQ-002")]
    #[sysml::rationale("Source: Descent propulsion system › Requirements (line 7): 'with hover time above the lunar surface to select the exact landing site'")]
    #[sysml::require_constraint(measured_hover_time <= max_hover_time)]
    #[derive(Debug, Clone, Copy)]
    pub struct LmHoverTimeRequirement {
        /// LIMIT: the source gives no numeric hover-time limit.
        #[sysml::attr(unit = "s", tbd_value = "hover time limit not stated in Descent propulsion system › Requirements (line 7)")]
        pub max_hover_time: Quantity<f64>,
        /// EVIDENCE: measured by a test case, no default.
        #[sysml::attr(unit = "s", evidence)]
        pub measured_hover_time: Quantity<f64>,
    }
}

/// Layer 3 (`H55b2ApolloSubsystems`): reusable hardware definitions plus the two mission parts.
#[sysml::package(name = "H55b2ApolloSubsystems")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::*;

    /// Provenance: Rocketdyne F-1 › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Source: Rocketdyne F-1 (line 3): "generating 1500000 lbf of thrust" (1500000 lbf = 6672332.4 N)
        #[sysml::attr(default = 6672332.4, unit = "N")]
        pub thrust: Quantity<f64>,
    }

    /// Provenance: Rocketdyne J-2 › Engine operation › Engine restart
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 › Engine operation › Engine restart (line 121): "The hold time between cutoff and restart was from a minimum of 1.5 hours" (1.5 h = 5400 s)
        #[sysml::attr(default = 5400.0, unit = "s")]
        pub restart_hold_time_min: Quantity<f64>,
        /// Source: Rocketdyne J-2 › Engine operation › Engine restart (line 121): "to a maximum of 6 hours" (6 h = 21600 s)
        #[sysml::attr(default = 21600.0, unit = "s")]
        pub restart_hold_time_max: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-IC first stage. Five F-1 engines in a quincunx.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "It provided 7,500,000 lbf of thrust at sea level" (= 33361662 N)
        #[sysml::attr(default = 33361662.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The S-IC had a dry mass of about 303000 lbs" (= 137449 kg)
        #[sysml::attr(default = 137449.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "powered by five Rocketdyne F-1 engines"
        #[sysml::attr(default = 5.0, dimensionless)]
        pub f1_engine_count: f64,
        #[sysml::part]
        pub f1_engine: F1Engine,
    }

    /// Provenance: Saturn V › Mission profile › S-II sequence
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        /// Source: Saturn V › Mission profile › S-II sequence (line 167): "After S-IC separation, the five J-2 engines were ignited"
        #[sysml::attr(default = 5.0, dimensionless)]
        pub j2_engine_count: f64,
        #[sysml::part]
        pub j2_engine: J2Engine,
    }

    /// Provenance: Saturn V › Mission profile › S-IVB sequence
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        /// Source: Saturn V › Mission profile › S-IVB sequence (line 171): "the S-IVB's single J-2 engine was ignited"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub j2_engine_count: f64,
        /// Source: Saturn V › Mission profile › S-IVB sequence (line 171): "The third stage burned for about 2.5 minutes until first cutoff" (2.5 min = 150 s)
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::part]
        pub j2_engine: J2Engine,
    }

    /// Provenance: Saturn V › Mission profile › S-II sequence. Computes the trajectory in real time.
    /// Source (line 167): "The instrument unit computed in real time the most fuel-efficient trajectory toward its target orbit."
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {}

    /// Provenance: Saturn V › Specifications; Saturn V › Mission profile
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
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory"
        #[sysml::attr(default = 2048.0, dimensionless)]
        pub erasable_memory_word_count: f64,
        /// Source: Apollo Guidance Computer (line 3): "and 36,864 words of read-only core rope memory"
        #[sysml::attr(default = 36864.0, dimensionless)]
        pub rope_memory_word_count: f64,
        /// Source: Apollo Guidance Computer (line 3): "The memory word length was 16 bits"
        #[sysml::attr(default = 16.0, dimensionless)]
        pub word_bit_count: f64,
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock."
        #[sysml::attr(default = 2048000.0, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SpsEngine {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (= 91188.5 N)
        #[sysml::attr(default = 91188.5, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Service Propulsion (SPS) engine mass: 6600 lb" (= 2993.7 kg)
        #[sysml::attr(default = 2993.7, unit = "kg")]
        pub engine_mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine propellants: 40590 lb" (= 18411.3 kg)
        #[sysml::attr(default = 18411.3, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Electrical power system
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "Electrical power was produced by three fuel cells"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: f64,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W)
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub fuel_cell_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub oxygen_tank_count: f64,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (= 147.9 kg per tank)
        #[sysml::attr(default = 147.9, unit = "kg")]
        pub lox_mass_per_tank: Quantity<f64>,
        #[sysml::part]
        pub sps_engine: SpsEngine,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (= 24521.2 kg)
        #[sysml::attr(default = 24521.2, unit = "kg")]
        pub mass: Quantity<f64>,
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Descent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    #[sysml::satisfy(req = DpsThrottleRequirement, id = "APOLLO-REQ-001")]
    pub struct DescentPropulsionSystem {
        /// Source: Descent propulsion system (line 3): "The engine could throttle between 1050 and(-) 10125 lbf" (10125 lbf = 45038.2 N)
        #[sysml::attr(default = 45038.2, unit = "N")]
        pub max_thrust: Quantity<f64>,
        /// Source: Descent propulsion system (line 3): "The engine could throttle between 1050 and(-) 10125 lbf" (1050 lbf = 4670.6 N)
        #[sysml::attr(default = 4670.6, unit = "N")]
        pub min_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb stored in four 67.3 ft3 propellant tanks" (= 8164.7 kg)
        #[sysml::attr(default = 8164.7, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "stored in four 67.3 ft3 propellant tanks"
        #[sysml::attr(default = 4.0, dimensionless)]
        pub propellant_tank_count: f64,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (= 15568.8 N)
        #[sysml::attr(default = 15568.8, unit = "N")]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (= 2352.8 kg)
        #[sysml::attr(default = 2352.8, unit = "kg")]
        pub aps_propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS specific impulse: 311 isp"
        #[sysml::attr(default = 311.0, unit = "s")]
        pub aps_specific_impulse: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "RCS thrusters: Sixteen × 100 lbf in four quads"
        #[sysml::attr(default = 16.0, dimensionless)]
        pub rcs_thruster_count: f64,
    }

    /// Provenance: Apollo Lunar Module › Specifications. Descent stage plus ascent stage.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    #[sysml::satisfy(req = LmHoverTimeRequirement, id = "APOLLO-REQ-002")]
    pub struct LunarModule {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
        #[sysml::part]
        pub descent_propulsion_system: DescentPropulsionSystem,
        #[sysml::part]
        pub ascent_stage: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Abstract mission: shared Saturn V, CSM and LM hardware reused by each mission.
    /// Provenance: Apollo 11 and Apollo 13 mission articles.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloMission {
        #[sysml::part]
        pub saturn_v: SaturnV,
        #[sysml::part]
        pub command_service_module: CommandServiceModule,
        #[sysml::part]
        pub lunar_module: LunarModule,
    }

    /// Apollo 11 mission part. Landed in the Sea of Tranquility, 20:17:40 UTC July 20 1969.
    /// Provenance: Apollo 11 › Mission › Landing (line 175)
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {
        /// Source: Apollo 11 › Mission › Landing (line 175): "the lunar module had landed safely on the Moon with 216 lb of usable fuel remaining" (= 97.98 kg)
        #[sysml::attr(default = 97.98, unit = "kg")]
        pub usable_propellant_at_landing: Quantity<f64>,
    }

    /// Apollo 13 mission part. An oxygen tank in the SM exploded two days into the mission.
    /// Provenance: Apollo 13 (line 9); Apollo 13 › Investigation and response › Review board (line 157)
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {
        /// Source: Apollo 13 (line 9): "the SM's oxygen tanks to space" (vented contents of both SM oxygen tanks)
        #[sysml::attr(default = 2.0, dimensionless)]
        pub oxygen_tanks_lost_count: f64,
        /// Source: Apollo 13 › Investigation and response › Review board (line 157): "over the next 130 minutes, entirely depleting the SM's oxygen supply" (130 min = 7800 s)
        #[sysml::attr(default = 7800.0, unit = "s")]
        pub oxygen_depletion_time: Quantity<f64>,
    }
}

/// Layer 4 (`H55b2ApolloContext`): the single top-level context composing both missions.
#[sysml::package(name = "H55b2ApolloContext")]
#[sysml::import("H55b2ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level system context: the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55b2ApolloSystem {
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
        assert!(sysml.contains("package H55b2ApolloContext"));

        let audit = audit_model_with_stdlib("h55b2_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55b2_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55b2_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn requirements_are_satisfied_and_hover_limit_is_tbd() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'APOLLO-REQ-001'> DpsThrottleRequirement"));
        assert!(sysml.contains("requirement def <'APOLLO-REQ-002'> LmHoverTimeRequirement"));
        assert!(sysml.contains("satisfy requirement"));
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert_eq!(tbds.len(), 1, "{tbds:#?}");
    }
}
