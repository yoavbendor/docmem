/// Layer 4 (`H55s2ApolloContext`): the single top-level context composing the Apollo 11 and 13 units.
#[sysml::package(name = "H55s2ApolloContext", require_source)]
#[sysml::import("H55s2ApolloTypes::*")]
#[sysml::import("H55s2ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Apollo 11 and 13 product line context.
    #[sysml::part]
    #[sysml::connect(interface = VhfLink, name = "lm5ToColumbia", from = lm_5.vhf, to = csm_107.vhf)]
    #[sysml::connect(interface = VhfLink, name = "lm7ToOdyssey", from = lm_7.vhf, to = csm_109.vhf)]
    #[derive(Debug, Clone, Copy)]
    pub struct H55s2ApolloSystem {
        #[sysml::part]
        pub csm_107: CsmColumbia,
        #[sysml::part]
        pub lm_5: LmEagle,
        #[sysml::part]
        pub csm_109: CsmOdyssey,
        #[sysml::part]
        pub lm_7: LmAquarius,
    }
}
//! `H55s2Apollo` system model, scaffolded by `rsysdsl new`.
//!
//! Layered structure (keep it this way as the model grows):
//! 1. `H55s2ApolloTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `H55s2ApolloRequirements` - requirements with document provenance.
//! 3. `H55s2ApolloSubsystems`   - reusable part definitions (the "boxes"); each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `H55s2ApolloContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! A package may only use elements from packages listed above it. Using types (ports, items)
//! needs `#[sysml::import("<Package>::*")]` (SysML side) AND `use super::<module>::*;` (Rust side);
//! `#[sysml::satisfy]` of a requirement in another package needs only the Rust `use`.
//!
//! Verify after every change (`rsysdsl` = `cargo install --path crates/sysml-cli` in the rsysdsl
//! repo, or run it there as `cargo run -q -p sysml-cli -- ...`):
//! ```text
//! cargo test            # run inside this crate's directory
//! cargo run -q --bin emit-h55s2-apollo -- -o target/h55s2_apollo.sysml --omit-std
//! rsysdsl audit --files target/h55s2_apollo.sysml --stdlib --strict --pretty
//! rsysdsl lint --files target/h55s2_apollo.sysml --strict --format markdown
//! rsysdsl tbd --files target/h55s2_apollo.sysml --format markdown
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
        assert!(sysml.contains("package H55s2ApolloContext"));

        let audit = audit_model_with_stdlib("h55s2_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55s2_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55s2_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn every_tbd_has_a_reason() {
        for t in sysml_emit::collect_tbd_ledger(&build_model()) {
            assert!(!t.reason.trim().is_empty(), "TBD without a reason: {t:#?}");
        }
    }
}
/// Layer 2 (`H55s2ApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55s2ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Descent orbit: the descent stage must bring pericynthion to within the stated limit.
    #[sysml::requirement(id = "A1113-REQ-001")]
    #[sysml::rationale("Source: Descent propulsion system › Requirements (line 7): \"an elliptical descent orbit with a pericynthion of 50000 ft\"")]
    #[sysml::require_constraint(measured_pericynthion <= max_pericynthion)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentOrbitReq {
        /// Source: Descent propulsion system › Requirements (line 7): "pericynthion of 50000 ft" (50000 ft = 15240 m)
        #[sysml::attr(default = 15240.0, unit = "m")]
        pub max_pericynthion: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_pericynthion: Quantity<f64>,
    }

    /// Mission rule: all fuel cells operational before entering lunar orbit.
    #[sysml::requirement(id = "A1113-REQ-002")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(required_fuel_cells <= operational_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellMissionRuleReq {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub required_fuel_cells: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub operational_fuel_cells: f64,
    }

    /// Throttle range: the descent engine is throttleable up to 60% of full thrust.
    #[sysml::requirement(id = "A1113-REQ-003")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(measured_max_throttle <= max_throttle)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsThrottleRangeReq {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.60, dimensionless)]
        pub max_throttle: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_max_throttle: f64,
    }

    /// Hover time: the commander has enough propellant to hover for up to a stated time.
    #[sysml::requirement(id = "A1113-REQ-004")]
    #[sysml::rationale("Source: Apollo Lunar Module (line 3): \"who had enough propellant to hover for up to two minutes\"")]
    #[sysml::require_constraint(measured_hover_time <= max_hover_time)]
    #[derive(Debug, Clone, Copy)]
    pub struct HoverTimeReq {
        /// Source: Apollo Lunar Module (line 3): "who had enough propellant to hover for up to two minutes" (two minutes = 120 s)
        #[sysml::attr(default = 120.0, unit = "s")]
        pub max_hover_time: Quantity<f64>,
        #[sysml::attr(unit = "s", evidence)]
        pub measured_hover_time: Quantity<f64>,
    }

    /// Surface stay: consumables are stored for a stated lunar surface stay.
    #[sysml::requirement(id = "A1113-REQ-005")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): \"a lunar surface stay of 48 hours initially\"")]
    #[sysml::require_constraint(measured_surface_stay <= max_surface_stay)]
    #[derive(Debug, Clone, Copy)]
    pub struct SurfaceStayReq {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "a lunar surface stay of 48 hours initially" (48 hours = 172800 s)
        #[sysml::attr(default = 172800.0, unit = "s")]
        pub max_surface_stay: Quantity<f64>,
        #[sysml::attr(unit = "s", evidence)]
        pub measured_surface_stay: Quantity<f64>,
    }
}
/// Layer 3 (`H55s2ApolloSubsystems`): reusable spacecraft blueprints (`part def`).
#[sysml::package(name = "H55s2ApolloSubsystems", require_source)]
#[sysml::import("H55s2ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Descent propulsion engine (DPS) of the lunar module descent stage (TRW LM descent engine).
    #[sysml::part]
    #[sysml::satisfy(req = DpsThrottleRangeReq, id = "A1113-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionEngine {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (10125 lbf = 45038 N)
        #[sysml::attr(default = 45038.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(default = 311.0, unit = "s")]
        pub isp: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.10, dimensionless)]
        pub throttle_min: f64,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(default = 0.60, dimensionless)]
        pub throttle_max: f64,
    }

    /// Descent stage: powered descent and landing.
    #[sysml::part]
    #[sysml::satisfy(req = DescentOrbitReq, id = "A1113-REQ-001")]
    #[sysml::satisfy(req = HoverTimeReq, id = "A1113-REQ-004")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "Mass including propellant: 22,783 lb" (22783 lb = 10334 kg)
        #[sysml::attr(default = 10334.0, unit = "kg")]
        pub mass_with_propellant: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (18000 lb = 8165 kg)
        #[sysml::attr(default = 8165.0, unit = "kg")]
        pub dps_propellant_mass: Quantity<f64>,
        #[sysml::part]
        pub dps: DescentPropulsionEngine,
    }

    /// Ascent propulsion engine (APS) of the lunar module ascent stage (Bell Aerospace LM Ascent Engine).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentPropulsionEngine {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "APS thrust: 3,500 lbf" (3500 lbf = 15569 N)
        #[sysml::attr(default = 15569.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "APS specific impulse: 311 isp"
        #[sysml::attr(default = 311.0, unit = "s")]
        pub isp: Quantity<f64>,
    }

    /// Reaction control thruster of the lunar module ascent stage.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct RcsThruster {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "RCS thrusters: Sixteen × 100 lbf in four quads" (100 lbf = 445 N)
        #[sysml::attr(default = 445.0, unit = "N")]
        pub thrust: Quantity<f64>,
    }

    /// VHF antenna of the lunar module ascent stage communications system.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct VhfAntenna {}

    /// Ascent stage: crew cabin and return to lunar orbit.
    #[sysml::part]
    #[sysml::satisfy(req = SurfaceStayReq, id = "A1113-REQ-005")]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "Crew: 2"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "Mass, dry: 4740 lb" (4740 lb = 2150 kg)
        #[sysml::attr(default = 2150.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "Mass, gross: 10300 lb" (10300 lb = 4672 kg)
        #[sysml::attr(default = 4672.0, unit = "kg")]
        pub gross_mass: Quantity<f64>,
        #[sysml::part]
        pub aps: AscentPropulsionEngine,
        #[sysml::part(mult = "16")]
        pub rcs_thruster: [RcsThruster; 16],
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "a very high frequency (VHF) communications system with two antennas"
        #[sysml::part(mult = "2")]
        pub vhf_antenna: [VhfAntenna; 2],
    }

    /// Lunar module (abstract class shared by every LM unit).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
    }

    /// LM-5 Eagle (Apollo 11 lunar module).
    #[sysml::part]
    #[sysml::specializes(LunarModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct LmEagle {
        #[sysml::port]
        pub vhf: VhfPort,
    }

    /// LM-7 Aquarius (Apollo 13 lunar module).
    #[sysml::part]
    #[sysml::specializes(LunarModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct LmAquarius {
        #[sysml::port]
        pub vhf: VhfPort,
    }

    /// Fuel cell of the service module electrical power system.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W)
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub rated_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 30.0, unit = "V")]
        pub dc_voltage: Quantity<f64>,
    }

    /// Service propulsion engine (SPS) of the service module (AJ10-137).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionEngine {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91189 N)
        #[sysml::attr(default = 91189.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(default = 314.0, unit = "s")]
        pub isp: Quantity<f64>,
    }

    /// Command and service module (abstract class shared by every CSM unit).
    #[sysml::part(abstract)]
    #[sysml::satisfy(req = FuelCellMissionRuleReq, id = "A1113-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (54060 lb = 24521 kg)
        #[sysml::attr(default = 24521.0, unit = "kg")]
        pub mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Length: 24.8 ft" (24.8 ft = 7.559 m)
        #[sysml::attr(default = 7.559, unit = "m")]
        pub length: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Diameter: 12.8 ft" (12.8 ft = 3.901 m)
        #[sysml::attr(default = 3.901, unit = "m")]
        pub diameter: Quantity<f64>,
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        #[sysml::part]
        pub sps: ServicePropulsionEngine,
    }

    /// CSM-107 Columbia (Apollo 11 command and service module).
    #[sysml::part]
    #[sysml::specializes(CommandServiceModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct CsmColumbia {
        #[sysml::port]
        pub vhf: Conjugated<VhfPort>,
    }

    /// CSM-109 Odyssey (Apollo 13 command and service module).
    #[sysml::part]
    #[sysml::specializes(CommandServiceModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct CsmOdyssey {
        #[sysml::port]
        pub vhf: Conjugated<VhfPort>,
    }
}
/// Layer 1 (`H55s2ApolloTypes`): ports and interfaces shared by the Apollo 11 and Apollo 13 spacecraft.
#[sysml::package(name = "H55s2ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Communication channel payload carried over the lunar module to command module VHF link.
    /// The antenna count is a multiplicity on the ascent stage (`vhf_antenna`), not an attribute here.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct VhfChannel {}

    /// Directed VHF output port of the lunar module.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct VhfPort {
        #[sysml::out_item]
        pub channel: VhfChannel,
    }

    /// Typed VHF interface between the lunar module and the command module.
    #[sysml::interface]
    pub struct VhfLink {
        #[sysml::end]
        pub source: VhfPort,
        #[sysml::end]
        pub sink: Conjugated<VhfPort>,
    }
}
