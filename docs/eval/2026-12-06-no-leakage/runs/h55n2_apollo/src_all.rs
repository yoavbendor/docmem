/// STEP 4 of 4 — Layer 4 (`H55n2ApolloContext`): the single top-level context composing the two missions.
#[sysml::package(name = "H55n2ApolloContext", require_source)]
#[sysml::import("H55n2ApolloTypes::*")]
#[sysml::import("H55n2ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level system context: the Apollo 11 and Apollo 13 missions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55n2ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11Mission,
        #[sysml::part]
        pub apollo_13: Apollo13Mission,
    }
}
//! `H55n2Apollo` system model, scaffolded by `rsysdsl new`.
//!
//! Layered structure (keep it this way as the model grows):
//! 1. `H55n2ApolloTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `H55n2ApolloRequirements` - requirements with document provenance.
//! 3. `H55n2ApolloSubsystems`   - reusable part definitions (the "boxes"); each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `H55n2ApolloContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! A package may only use elements from packages listed above it. Using types (ports, items)
//! needs `#[sysml::import("<Package>::*")]` (SysML side) AND `use super::<module>::*;` (Rust side);
//! `#[sysml::satisfy]` of a requirement in another package needs only the Rust `use`.
//!
//! Verify after every change (`rsysdsl` = `cargo install --path crates/sysml-cli` in the rsysdsl
//! repo, or run it there as `cargo run -q -p sysml-cli -- ...`):
//! ```text
//! cargo test            # run inside this crate's directory
//! cargo run -q --bin emit-h55n2-apollo -- -o target/h55n2_apollo.sysml --omit-std
//! rsysdsl audit --files target/h55n2_apollo.sysml --stdlib --strict --pretty
//! rsysdsl lint --files target/h55n2_apollo.sysml --strict --format markdown
//! rsysdsl tbd --files target/h55n2_apollo.sysml --format markdown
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
        assert!(sysml.contains("package H55n2ApolloContext"));

        let audit = audit_model_with_stdlib("h55n2_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55n2_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55n2_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn every_tbd_has_a_reason() {
        for t in sysml_emit::collect_tbd_ledger(&build_model()) {
            assert!(!t.reason.trim().is_empty(), "TBD without a reason: {t:#?}");
        }
    }
}
/// STEP 2 of 4 — Layer 2 (`H55n2ApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55n2ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Lunar module surface stay endurance (48 hours = 172800 s).
    #[sysml::requirement(id = "REQ-LM-001")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): \"sufficient for a lunar surface stay of 48 hours initially\"")]
    #[sysml::require_constraint(required_surface_stay <= measured_surface_stay)]
    #[derive(Debug, Clone, Copy)]
    pub struct SurfaceStayReq {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "sufficient for a lunar surface stay of 48 hours initially"
        #[sysml::attr(unit = "s", default = 172800.0)]
        pub required_surface_stay: Quantity<f64>,
        #[sysml::attr(unit = "s", evidence)]
        pub measured_surface_stay: Quantity<f64>,
    }

    /// Saturn V trans-lunar payload capability.
    #[sysml::requirement(id = "REQ-SV-001")]
    #[sysml::rationale("Source: Saturn V › Specifications (line 63): \"could send about 43500 kg to the Moon\"")]
    #[sysml::require_constraint(required_tli_payload <= measured_tli_payload)]
    #[derive(Debug, Clone, Copy)]
    pub struct TliPayloadReq {
        /// Source: Saturn V › Specifications (line 63): "could send about 43500 kg to the Moon"
        #[sysml::attr(unit = "kg", default = 43500.0)]
        pub required_tli_payload: Quantity<f64>,
        #[sysml::attr(unit = "kg", evidence)]
        pub measured_tli_payload: Quantity<f64>,
    }

    /// Saturn V low Earth orbit payload capacity.
    #[sysml::requirement(id = "REQ-SV-002")]
    #[sysml::rationale("Source: Saturn V › Specifications (line 63): \"with a low Earth orbit (LEO) payload capacity of about 140000 kg\"")]
    #[sysml::require_constraint(required_leo_payload <= measured_leo_payload)]
    #[derive(Debug, Clone, Copy)]
    pub struct LeoPayloadReq {
        /// Source: Saturn V › Specifications (line 63): "with a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(unit = "kg", default = 140000.0)]
        pub required_leo_payload: Quantity<f64>,
        #[sysml::attr(unit = "kg", evidence)]
        pub measured_leo_payload: Quantity<f64>,
    }
}
/// STEP 3 of 4 — Layer 3 (`H55n2ApolloSubsystems`): reusable hardware definitions and the two mission parts.
#[sysml::package(name = "H55n2ApolloSubsystems", require_source)]
#[sysml::import("H55n2ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Rocketdyne F-1 first-stage engine (five per S-IC).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Source: Rocketdyne F-1 › Design (line 23): "generating 1500000 lbf of thrust" (1500000 lbf = 6672332.4 N)
        #[sysml::attr(unit = "N", default = 6672332.4)]
        pub thrust: Quantity<f64>,
    }

    /// Rocketdyne J-2 engine (five in the S-II, one in the S-IVB).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 › Engine operation › Engine restart (line 121): "The hold time between cutoff and restart was from a minimum of 1.5 hours to a maximum of 6 hours" (1.5 h = 5400 s)
        #[sysml::attr(unit = "s", default = 5400.0)]
        pub restart_hold_min: Quantity<f64>,
        /// Source: Rocketdyne J-2 › Engine operation › Engine restart (line 121): "The hold time between cutoff and restart was from a minimum of 1.5 hours to a maximum of 6 hours" (6 h = 21600 s)
        #[sysml::attr(unit = "s", default = 21600.0)]
        pub restart_hold_max: Quantity<f64>,
    }

    /// Common launch-stage features, declared once; each stage redefines its values.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct LaunchStage {
        #[sysml::attr(unit = "N", tbd_value = "varies per stage; each stage redefines thrust below")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "s", tbd_value = "varies per stage; each stage redefines burn time below")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies per stage; each stage redefines dry mass below")]
        pub dry_mass: Quantity<f64>,
    }

    /// S-IC first stage (Boeing; five F-1 engines).
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Source: Saturn V › Specifications (line 63): "It provided 7,500,000 lbf of thrust at sea level." (7,500,000 lbf = 33361662 N)
        #[sysml::attr(redefines = "thrust", unit = "N", default = 33361662.0)]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 150.0)]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "The S-IC had a dry mass of about 303000 lbs." (303000 lb = 137438.9 kg)
        #[sysml::attr(redefines = "dryMass", unit = "kg", default = 137438.9)]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 63): "powered by five Rocketdyne F-1 engines arrayed in a quincunx"
        #[sysml::part(mult = "5")]
        pub f1: [F1Engine; 5],
    }

    /// S-II second stage (North American Aviation; five J-2 engines).
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "with 1000000 lbf of thrust in a vacuum" (1000000 lbf = 4448221.6 N)
        #[sysml::attr(redefines = "thrust", unit = "N", default = 4448221.6)]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 395.0)]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (95000 lb = 43091.3 kg)
        #[sysml::attr(redefines = "dryMass", unit = "kg", default = 43091.3)]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "it had five Rocketdyne J-2 engines"
        #[sysml::part(mult = "5")]
        pub j2: [J2Engine; 5],
    }

    /// S-IVB third stage (single J-2, restartable for trans-lunar injection).
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        /// Source: Saturn V › Mission profile › S-IVB sequence (line 171): "The third stage burned for about 2.5 minutes" (2.5 min = 150 s)
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 150.0)]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Mission profile › S-IVB sequence (line 171): "the S-IVB's single J-2 engine was ignited"
        #[sysml::part(mult = "1")]
        pub j2: [J2Engine; 1],
    }

    /// Instrument Unit (guidance and sequencing ring above the S-IVB).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        #[sysml::attr(unit = "kg", tbd_value = "IU mass is not stated in the verified passages")]
        pub mass: Quantity<f64>,
    }

    /// Saturn V launch vehicle (three stages plus the Instrument Unit).
    #[sysml::part]
    #[sysml::satisfy(req = TliPayloadReq, id = "REQ-SV-001")]
    #[sysml::satisfy(req = LeoPayloadReq, id = "REQ-SV-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        /// Source: Saturn V › Specifications (line 63): "with a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(unit = "kg", default = 140000.0)]
        pub leo_payload_mass: Quantity<f64>,
        #[sysml::part]
        pub s_ic: SIcStage,
        #[sysml::part]
        pub s_ii: SIiStage,
        #[sysml::part]
        pub s_ivb: SIvbStage,
        #[sysml::part]
        pub iu: InstrumentUnit,
        #[sysml::port]
        pub payload_port: StageInterfacePort,
    }

    /// Apollo guidance computer (one in the CM, one in the LM; Block II).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer › Design › Timing (line 51): "The AGC timing reference came from a 2.048 MHz crystal clock."
        #[sysml::attr(unit = "Hz", default = 2048000.0)]
        pub clock_frequency: Quantity<f64>,
        /// Source: Apollo Guidance Computer › Design › Memory (line 39): "The Block II computer had 2,048 words of erasable magnetic-core memory"
        #[sysml::attr(dimensionless, default = 2048.0)]
        pub erasable_words: f64,
        /// Source: Apollo Guidance Computer › Design › Memory (line 39): "36,864 words of read-only core rope memory"
        #[sysml::attr(dimensionless, default = 36864.0)]
        pub rope_words: f64,
    }

    /// Service propulsion system engine (CSM).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionEngine {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91188.5 N)
        #[sysml::attr(unit = "N", default = 91188.5)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(unit = "s", default = 314.0)]
        pub isp: Quantity<f64>,
    }

    /// Electrical power system fuel cell (three per service module).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W)
        #[sysml::attr(unit = "W", default = 1400.0)]
        pub rated_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "V", default = 30.0)]
        pub voltage: Quantity<f64>,
    }

    /// Cryogenic liquid oxygen tank in the service module (two as flown on Apollo 11 and 13).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (326 lb = 147.9 kg)
        #[sysml::attr(unit = "kg", default = 147.9)]
        pub propellant_mass: Quantity<f64>,
    }

    /// Service module: propulsion, fuel cells and oxygen storage.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Spacecraft delta-v: 9200 ft/s" (9200 ft/s = 2804.2 m/s)
        #[sysml::attr(unit = "m/s", default = 2804.2)]
        pub spacecraft_delta_v: Quantity<f64>,
        #[sysml::part]
        pub sps: ServicePropulsionEngine,
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        #[sysml::part(mult = "2")]
        pub o2_tank: [OxygenTank; 2],
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Command module: crew cabin and guidance computer.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        /// Source: Apollo command and service module (line 3): "carried a crew of three astronauts"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub crew_size: f64,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
    }

    /// Command and service module (CSM).
    #[sysml::part]
    #[sysml::connect(interface = PowerLink, name = "smToCmUmbilical", from = service_module.power_out, to = command_module.power_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (54060 lb = 24521.2 kg)
        #[sysml::attr(unit = "kg", default = 24521.2)]
        pub mass: Quantity<f64>,
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
        #[sysml::port]
        pub launch_port: Conjugated<StageInterfacePort>,
        #[sysml::port]
        pub docking_port: DockingPort,
    }

    /// Descent Propulsion System engine (TRW LMDE, throttleable).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionEngine {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust" (10125 lbf = 45038.2 N)
        #[sysml::attr(unit = "N", default = 45038.2)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(unit = "s", default = 311.0)]
        pub isp: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" (10% as fraction)
        #[sysml::attr(dimensionless, default = 0.1)]
        pub throttle_min: f64,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" (60% as fraction)
        #[sysml::attr(dimensionless, default = 0.6)]
        pub throttle_max: f64,
    }

    /// LM descent stage: landing propulsion and four propellant tanks.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LmDescentStage {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb stored in four 67.3 ft3 propellant tanks" (18000 lb = 8164.7 kg)
        #[sysml::attr(unit = "kg", default = 8164.7)]
        pub propellant_mass: Quantity<f64>,
        #[sysml::part]
        pub dps: DescentPropulsionEngine,
    }

    /// Ascent Propulsion System engine (Bell LMAE).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentPropulsionEngine {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N)
        #[sysml::attr(unit = "N", default = 15568.8)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS specific impulse: 311 isp"
        #[sysml::attr(unit = "s", default = 311.0)]
        pub isp: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (5187 lb = 2352.8 kg)
        #[sysml::attr(unit = "kg", default = 2352.8)]
        pub propellant_mass: Quantity<f64>,
    }

    /// LM ascent stage: crew cabin, life support and ascent propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LmAscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub crew_capacity: f64,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, dry: 4740 lb" (4740 lb = 2150.0 kg)
        #[sysml::attr(unit = "kg", default = 2150.0)]
        pub dry_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, gross: 10300 lb" (10300 lb = 4672.0 kg)
        #[sysml::attr(unit = "kg", default = 4672.0)]
        pub gross_mass: Quantity<f64>,
        #[sysml::part]
        pub aps: AscentPropulsionEngine,
    }

    /// Apollo Lunar Module (shared definition used by both missions).
    #[sysml::part]
    #[sysml::satisfy(req = SurfaceStayReq, id = "REQ-LM-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::part]
        pub descent_stage: LmDescentStage,
        #[sysml::part]
        pub ascent_stage: LmAscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::port]
        pub docking_port: Conjugated<DockingPort>,
    }

    /// Abstract lunar mission: shared Saturn V, CSM and LM definitions and their wiring.
    #[sysml::part(abstract)]
    #[sysml::connect(interface = StageInterfaceLink, name = "saturnVToCsm", from = saturn_v.payload_port, to = csm.launch_port)]
    #[sysml::connect(interface = DockingLink, name = "csmToLmDocking", from = csm.docking_port, to = lm.docking_port)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarMission {
        #[sysml::part]
        pub saturn_v: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Apollo 11 mission: specializes the shared lunar mission and adds its landing facts.
    #[sysml::part]
    #[sysml::specializes(LunarMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {
        /// Source: Apollo 11 › Mission › Landing (line 171): "with 216 lb of usable fuel remaining" (216 lb = 98.0 kg)
        #[sysml::attr(unit = "kg", default = 98.0)]
        pub landing_propellant_remaining: Quantity<f64>,
        /// Source: Apollo 11 (line 3): "they spent around two and a half hours walking on the surface" (2.5 h = 9000 s)
        #[sysml::attr(unit = "s", default = 9000.0)]
        pub surface_eva_duration: Quantity<f64>,
        /// Source: Apollo 11 (line 3): "collecting 21.5 kg (47.5 lb) of lunar material"
        #[sysml::attr(unit = "kg", default = 21.5)]
        pub lunar_samples_mass: Quantity<f64>,
    }

    /// Apollo 13 mission: specializes the shared lunar mission and adds the oxygen tank failure facts.
    #[sysml::part]
    #[sysml::specializes(LunarMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {
        /// Source: Apollo 13 (line 9): "vented the contents of both of the SM's oxygen tanks to space"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub oxygen_tanks_vented: f64,
        /// Source: Apollo 13 (line 9): "so it could support three men for four days"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub lifeboat_crew: f64,
        /// Source: Apollo 13 (line 9): "so it could support three men for four days" (4 days = 345600 s)
        #[sysml::attr(unit = "s", default = 345600.0)]
        pub lifeboat_duration: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 111): "At 61:29:43.49 the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory."
        #[sysml::attr(unit = "s", default = 34.23)]
        pub return_dps_burn_duration: Quantity<f64>,
    }
}
/// STEP 1 of 4 — Layer 1 (`H55n2ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55n2ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Abstract parent for the Apollo interfaces.
    #[sysml::interface(abstract)]
    pub struct ApolloChannel {}

    /// Mechanical load carried across the Saturn V / spacecraft stack interface.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StageLoad {
        #[sysml::attr(unit = "N", tbd_value = "no stack-interface load is stated in the verified passages")]
        pub load: Quantity<f64>,
    }

    /// Electrical power carried across the CSM umbilical.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerFlow {
        #[sysml::attr(unit = "W", tbd_value = "no umbilical power rating is stated in the verified passages")]
        pub power: Quantity<f64>,
    }

    /// Mechanical load carried across the CSM-LM docking interface.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DockingLoad {
        #[sysml::attr(unit = "N", tbd_value = "no docking load is stated in the verified passages")]
        pub load: Quantity<f64>,
    }

    /// Directed stack port (Saturn V payload side).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StageInterfacePort {
        #[sysml::out_item]
        pub stage: StageLoad,
    }

    /// Directed electrical port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub flow: PowerFlow,
    }

    /// Directed docking port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DockingPort {
        #[sysml::out_item]
        pub docking: DockingLoad,
    }

    /// Saturn V to spacecraft stack interface.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct StageInterfaceLink {
        #[sysml::end]
        pub source: StageInterfacePort,
        #[sysml::end]
        pub sink: Conjugated<StageInterfacePort>,
    }

    /// Service module to command module electrical umbilical.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// CSM to LM docking interface.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct DockingLink {
        #[sysml::end]
        pub source: DockingPort,
        #[sysml::end]
        pub sink: Conjugated<DockingPort>,
    }
}
