/// STEP 4 of 4 — Layer 4 (`H55n1ApolloContext`): the single top-level context.
#[sysml::package(name = "H55n1ApolloContext", require_source)]
#[sysml::import("H55n1ApolloTypes::*")]
#[sysml::import("H55n1ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level system context: the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55n1ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11Mission,
        #[sysml::part]
        pub apollo_13: Apollo13Mission,
    }
}
//! `H55n1Apollo` system model, scaffolded by `rsysdsl new`.
//!
//! Layered structure (keep it this way as the model grows):
//! 1. `H55n1ApolloTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `H55n1ApolloRequirements` - requirements with document provenance.
//! 3. `H55n1ApolloSubsystems`   - reusable part definitions (the "boxes"); each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `H55n1ApolloContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! A package may only use elements from packages listed above it. Using types (ports, items)
//! needs `#[sysml::import("<Package>::*")]` (SysML side) AND `use super::<module>::*;` (Rust side);
//! `#[sysml::satisfy]` of a requirement in another package needs only the Rust `use`.
//!
//! Verify after every change (`rsysdsl` = `cargo install --path crates/sysml-cli` in the rsysdsl
//! repo, or run it there as `cargo run -q -p sysml-cli -- ...`):
//! ```text
//! cargo test            # run inside this crate's directory
//! cargo run -q --bin emit-h55n1-apollo -- -o target/h55n1_apollo.sysml --omit-std
//! rsysdsl audit --files target/h55n1_apollo.sysml --stdlib --strict --pretty
//! rsysdsl lint --files target/h55n1_apollo.sysml --strict --format markdown
//! rsysdsl tbd --files target/h55n1_apollo.sysml --format markdown
//! ```
//!
//! Gaps in the source are TBDs, never invented values: `tbd_value = "reason"` (value not
//! given), `tbd_unit = "reason"` (unit not given), `#[sysml::tbd(reason = "...")]` (element
//! open), `#[sysml::connect(tbd = "reason", ...)]` (link whose protocol is open). Each is
//! emitted as `@TBD`, listed by `rsysdsl tbd`, and must be resolved by its `resolve_by` phase
//! (`rsysdsl audit --maturity <phase> --strict`).

//! Split layout: each package lives in its own file (`src/types.rs`, `src/requirements.rs`,
//! `src/subsystems.rs`, `src/context.rs`); edit those, not this file. Every attribute
//! with a value needs a `/// Source: <doc> › <section> (line N): "quote"` line.

use sysml_dsl::prelude::*;

include!("types.rs");

include!("requirements.rs");

include!("subsystems.rs");

include!("context.rs");

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules (in layer
/// order) into one `sysml_ir::Model`. Specialize sysml-std bases (`use sysml_std::prelude::*;`
/// and `#[sysml::import("SysmlStdPower::*")]` etc.) instead of reinventing them; emit with
/// `--omit-std` to keep the library packages out of the `.sysml` file.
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
        assert!(sysml.contains("package H55n1ApolloContext"));

        let audit = audit_model_with_stdlib("h55n1_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55n1_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55n1_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn every_tbd_has_a_reason() {
        for t in sysml_emit::collect_tbd_ledger(&build_model()) {
            assert!(!t.reason.trim().is_empty(), "TBD without a reason: {t:#?}");
        }
    }
}
/// STEP 2 of 4 — Layer 2 (`H55n1ApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55n1ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Mission rules: all fuel cells must be operational before entering lunar orbit.
    #[sysml::requirement(id = "REQ-H55-001")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(fuel_cells_operational >= required_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellsOperationalReq {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "Electrical power was produced by three fuel cells"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub required_fuel_cells: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub fuel_cells_operational: f64,
    }

    /// DPS throttle lower bound stated in the descent stage specification.
    #[sysml::requirement(id = "REQ-H55-002")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(measured_min_throttle <= min_throttle_limit)]
    #[sysml::require_constraint(measured_max_throttle >= max_throttle_limit)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleReq {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.10, dimensionless)]
        pub min_throttle_limit: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_min_throttle: f64,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.60, dimensionless)]
        pub max_throttle_limit: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_max_throttle: f64,
    }
}
/// STEP 3 of 4 — Layer 3 (`H55n1ApolloSubsystems`): reusable hardware and mission blueprints.
#[sysml::package(name = "H55n1ApolloSubsystems", require_source)]
#[sysml::import("H55n1ApolloTypes::*")]
#[sysml::import("H55n1ApolloRequirements::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Rocketdyne F-1 engine (S-IC).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        #[sysml::attr(unit = "N", tbd_value = "per-engine thrust for Apollo 11/13 is not stated in the read sources (only an Apollo 15 figure exists)")]
        pub thrust: Quantity<f64>,
    }

    /// Rocketdyne J-2 engine (S-II, S-IVB).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 (line 3): "each engine producing 1033.1 kN of thrust in vacuum"
        #[sysml::attr(default = 1033100.0, unit = "N")]
        pub thrust: Quantity<f64>,
    }

    /// S-IC first stage.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        #[sysml::part(mult = "5")]
        pub f1_engines: [F1Engine; 5],
        /// Source: Saturn V › Specifications (line 63): "It provided 7,500,000 lbf of thrust at sea level." (7,500,000 lbf = 33361662 N)
        #[sysml::attr(default = 33361662.0, unit = "N")]
        pub thrust_sea_level: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "The S-IC had a dry mass of about 303000 lbs." (303000 lb = 137438.9 kg)
        #[sysml::attr(default = 137438.9, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
    }

    /// S-II second stage.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIIStage {
        #[sysml::part(mult = "5")]
        pub j2_engines: [J2Engine; 5],
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "accelerated the Saturn V through the upper atmosphere with 1000000 lbf of thrust in a vacuum" (1000000 lbf = 4448222 N)
        #[sysml::attr(default = 4448222.0, unit = "N")]
        pub thrust_vacuum: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (95000 lb = 43091.3 kg)
        #[sysml::attr(default = 43091.3, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
    }

    /// S-IVB third stage (single J-2, restartable for trans-lunar injection).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIVBStage {
        #[sysml::part]
        pub j2_engine: J2Engine,
        /// Source: Saturn V › Mission profile › S-IVB sequence (line 171): "The third stage burned for about 2.5 minutes until first cutoff" (2.5 min = 150 s)
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
    }

    /// Saturn V instrument unit (hosts the LVDC).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {}

    /// Saturn V launch vehicle (reused by every mission).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        #[sysml::part]
        pub instrument_unit: InstrumentUnit,
        #[sysml::part]
        pub s_ic: SIcStage,
        #[sysml::part]
        pub s_ii: SIIStage,
        #[sysml::part]
        pub s_ivb: SIVBStage,
        /// Source: Saturn V › Specifications (line 63): "could send about 43500 kg to the Moon"
        #[sysml::attr(default = 43500.0, unit = "kg")]
        pub lunar_payload_mass: Quantity<f64>,
    }

    /// Apollo guidance computer (AGC), installed in the CM and the LM.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AgcComputer {
        /// Source: Apollo Guidance Computer (line 3): "The AGC has a 16-bit word length"
        #[sysml::attr(default = 16.0, dimensionless)]
        pub word_length: f64,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory"
        #[sysml::attr(default = 2048.0, dimensionless)]
        pub erasable_memory_words: f64,
        /// Source: Apollo Guidance Computer (line 3): "and 36,864 words of read-only core rope memory"
        #[sysml::attr(default = 36864.0, dimensionless)]
        pub rope_memory_words: f64,
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock" (2.048 MHz = 2048000 Hz)
        #[sysml::attr(default = 2048000.0, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
    }

    /// Fuel cell of the service module electrical power system.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each measuring 44 in tall by 22 in in diameter and weighing 245 lb" (245 lb = 111.1 kg)
        #[sysml::attr(default = 111.1, unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Cryogenic oxygen tank of the service module.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen" (326 lb = 147.9 kg)
        #[sysml::attr(default = 147.9, unit = "kg")]
        pub oxygen_mass: Quantity<f64>,
    }

    /// Service propulsion system (SPS) propellant tanks.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionSystem {
        /// Source: Apollo command and service module › Development history › Construction (line 209): "contained 13923 lb of oxidizer" (13923 lb = 6315.4 kg)
        #[sysml::attr(default = 6315.4, unit = "kg")]
        pub oxidizer_sump_mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Construction (line 209): "held 11,284 lb of oxidizer" (11284 lb = 5118.3 kg)
        #[sysml::attr(default = 5118.3, unit = "kg")]
        pub oxidizer_storage_mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Construction (line 209): "held 8708 lb of fuel" (8708 lb = 3949.9 kg)
        #[sysml::attr(default = 3949.9, unit = "kg")]
        pub fuel_sump_mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Construction (line 209): "held 7058 lb of fuel" (7058 lb = 3201.5 kg)
        #[sysml::attr(default = 3201.5, unit = "kg")]
        pub fuel_storage_mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Service propulsion system (line 221): "to produce 20500 lbf of thrust" (20500 lbf = 91188.5 N)
        #[sysml::attr(default = 91188.5, unit = "N")]
        pub thrust: Quantity<f64>,
    }

    /// Apollo service module (SM): electrical power, oxygen and service propulsion.
    #[sysml::part]
    #[sysml::satisfy(req = FuelCellsOperationalReq, id = "REQ-H55-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        #[sysml::part(mult = "3")]
        pub fuel_cells: [FuelCell; 3],
        #[sysml::part(mult = "2")]
        pub oxygen_tanks: [OxygenTank; 2],
        #[sysml::part]
        pub sps: ServicePropulsionSystem,
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Apollo command module (CM).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::part]
        pub agc: AgcComputer,
    }

    /// Command and service module (CSM) pair.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    #[sysml::connect(interface = PowerLink, name = "smToCmPower", from = sm.power_out, to = cm.power_in)]
    pub struct CommandServiceModule {
        #[sysml::part]
        pub cm: CommandModule,
        #[sysml::part]
        pub sm: ServiceModule,
    }

    /// Lunar module descent propulsion system (DPS).
    #[sysml::part]
    #[sysml::satisfy(req = DpsThrottleReq, id = "REQ-H55-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (10125 lbf = 45038.2 N)
        #[sysml::attr(default = 45038.2, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.10, dimensionless)]
        pub min_throttle: f64,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.60, dimensionless)]
        pub max_throttle: f64,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (18000 lb = 8164.7 kg)
        #[sysml::attr(default = 8164.7, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// LM descent stage: landing propulsion and landing gear.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
    }

    /// LM ascent stage: crew cabin and ascent propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N)
        #[sysml::attr(default = 15568.8, unit = "N")]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (5187 lb = 2352.8 kg)
        #[sysml::attr(default = 2352.8, unit = "kg")]
        pub aps_propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_capacity: f64,
    }

    /// Apollo Lunar Module (LM).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
        #[sysml::part]
        pub agc: AgcComputer,
    }

    /// Abstract Apollo mission: the Saturn V, CSM and LM stack shared by every mission.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloMission {
        #[sysml::part]
        pub saturn_v: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Apollo 11 mission: specializes the shared mission stack.
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {
        /// Source: Apollo 11 › Mission › Landing (line 167): "with 216 lb of usable fuel remaining" (216 lb = 98.0 kg)
        #[sysml::attr(default = 98.0, unit = "kg")]
        pub usable_fuel_at_landing: Quantity<f64>,
    }

    /// Apollo 13 mission: specializes the shared mission stack.
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): "The accident happened at 55:54:53" (mission elapsed time 55 h 54 min 53 s = 201293 s)
        #[sysml::attr(default = 201293.0, unit = "s")]
        pub oxygen_tank_failure_time: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 113): "the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory"
        #[sysml::attr(default = 34.23, unit = "s")]
        pub dps_return_burn_time: Quantity<f64>,
    }
}
/// STEP 1 of 4 — Layer 1 (`H55n1ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55n1ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power carried across the service-module-to-command-module interface.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerFlow {
        #[sysml::attr(unit = "V", tbd_value = "CSM bus voltage is not stated in the read sources")]
        pub voltage: Quantity<f64>,
    }

    /// Directed electrical power output port (connect to `Conjugated<PowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: PowerFlow,
    }

    /// Typed interface carrying electrical power from the service module to the command module.
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }
}
