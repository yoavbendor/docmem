/// STEP 4 of 4 — Layer 4 (`H55s1ApolloContext`): the single top-level context composing the missions.
#[sysml::package(name = "H55s1ApolloContext", require_source)]
#[sysml::import("H55s1ApolloTypes::*")]
#[sysml::import("H55s1ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Apollo 11 and Apollo 13 product line context.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55s1ApolloSystem {
        #[sysml::part]
        pub apollo11: Apollo11Spacecraft,
        #[sysml::part]
        pub apollo13: Apollo13Spacecraft,
    }
}
//! `H55s1Apollo` system model, scaffolded by `rsysdsl new`.
//!
//! Layered structure (keep it this way as the model grows):
//! 1. `H55s1ApolloTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `H55s1ApolloRequirements` - requirements with document provenance.
//! 3. `H55s1ApolloSubsystems`   - reusable part definitions (the "boxes"); each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `H55s1ApolloContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! A package may only use elements from packages listed above it. Using types (ports, items)
//! needs `#[sysml::import("<Package>::*")]` (SysML side) AND `use super::<module>::*;` (Rust side);
//! `#[sysml::satisfy]` of a requirement in another package needs only the Rust `use`.
//!
//! Verify after every change (`rsysdsl` = `cargo install --path crates/sysml-cli` in the rsysdsl
//! repo, or run it there as `cargo run -q -p sysml-cli -- ...`):
//! ```text
//! cargo test            # run inside this crate's directory
//! cargo run -q --bin emit-h55s1-apollo -- -o target/h55s1_apollo.sysml --omit-std
//! rsysdsl audit --files target/h55s1_apollo.sysml --stdlib --strict --pretty
//! rsysdsl lint --files target/h55s1_apollo.sysml --strict --format markdown
//! rsysdsl tbd --files target/h55s1_apollo.sysml --format markdown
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
        assert!(sysml.contains("package H55s1ApolloContext"));

        let audit = audit_model_with_stdlib("h55s1_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55s1_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55s1_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn every_tbd_has_a_reason() {
        for t in sysml_emit::collect_tbd_ledger(&build_model()) {
            assert!(!t.reason.trim().is_empty(), "TBD without a reason: {t:#?}");
        }
    }
}
/// STEP 2 of 4 — Layer 2 (`H55s1ApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55s1ApolloRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// LM consumables (battery, water, oxygen) stored for an initial lunar surface stay.
    #[sysml::requirement(id = "H55S1-REQ-001")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): \"Electrical storage batteries, cooling water, and breathing oxygen were stored in amounts sufficient for a lunar surface stay of 48 hours initially\"")]
    #[sysml::require_constraint(required_stay <= provided_stay)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarSurfaceStayReq {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "48 hours initially" (48 h = 172800 s)
        #[sysml::attr(unit = "s", default = 172800.0)]
        pub required_stay: Quantity<f64>,
        #[sysml::attr(unit = "s", evidence)]
        pub provided_stay: Quantity<f64>,
    }

    /// Mission rule for entering lunar orbit with the service module fuel cells.
    #[sysml::requirement(id = "H55S1-REQ-002")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(required_fuel_cells <= operational_fuel_cells)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarOrbitFuelCellReq {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" ("all fuel cells" = all three)
        #[sysml::attr(dimensionless, default = 3.0)]
        pub required_fuel_cells: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub operational_fuel_cells: f64,
    }

    /// Upper limit of the descent engine throttle range.
    #[sysml::requirement(id = "H55S1-REQ-003")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 161): \"throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(throttle_setting <= max_throttle)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsMaxThrottleReq {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "throttleable between 10% and 60% of full thrust" (60% = 0.60)
        #[sysml::attr(dimensionless, default = 0.60)]
        pub max_throttle: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub throttle_setting: f64,
    }

    /// Lower limit of the descent engine throttle range.
    #[sysml::requirement(id = "H55S1-REQ-004")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (line 161): \"throttleable between 10% and 60% of full thrust\"")]
    #[sysml::require_constraint(min_throttle <= throttle_setting)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsMinThrottleReq {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "throttleable between 10% and 60% of full thrust" (10% = 0.10)
        #[sysml::attr(dimensionless, default = 0.10)]
        pub min_throttle: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub throttle_setting: f64,
    }

    /// Oxygen tank operating limit: no operation below 50% tank capacity.
    #[sysml::requirement(id = "H55S1-REQ-005")]
    #[sysml::rationale("Source: Apollo command and service module › Development history › Electrical power system (line 237): \"a third oxygen tank was added to obviate operation below 50% tank capacity\"")]
    #[sysml::require_constraint(min_tank_fraction <= tank_fraction)]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTankFractionReq {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "obviate operation below 50% tank capacity" (50% = 0.50)
        #[sysml::attr(dimensionless, default = 0.50)]
        pub min_tank_fraction: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub tank_fraction: f64,
    }
}
/// STEP 3 of 4 — Layer 3 (`H55s1ApolloSubsystems`): reusable subsystem blueprints, units and spacecraft.
#[sysml::package(name = "H55s1ApolloSubsystems", require_source)]
#[sysml::import("H55s1ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Service module fuel cell (electrical power generator). Mass converted from 245 lb.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "W", default = 1400.0)]
        pub rated_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "V", default = 30.0)]
        pub output_voltage: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "weighing 245 lb" (245 lb = 111.13 kg)
        #[sysml::attr(unit = "kg", default = 111.13)]
        pub mass: Quantity<f64>,
    }

    /// Service module cryogenic oxygen tank. Diameter converted from 26 in; mass from 326 lb.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks" (26 in = 0.6604 m)
        #[sysml::attr(unit = "m", default = 0.6604)]
        pub diameter: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (326 lb = 147.87 kg)
        #[sysml::attr(unit = "kg", default = 147.87)]
        pub liquid_oxygen_mass: Quantity<f64>,
    }

    /// Lunar module silver-zinc battery. Capacity 296 Ah = 1065600 A*s (1 Ah = 3600 A*s).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LmBattery {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "296 ampere hour Silver-zinc batteries"
        #[sysml::attr(unit = "A*s", default = 1065600.0)]
        pub capacity: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "125 lb each" (125 lb = 56.70 kg)
        #[sysml::attr(unit = "kg", default = 56.70)]
        pub mass: Quantity<f64>,
    }

    /// Lunar module descent stage (descent engine and propellant).
    #[sysml::part]
    #[sysml::satisfy(req = DpsMaxThrottleReq, id = "H55S1-REQ-003")]
    #[sysml::satisfy(req = DpsMinThrottleReq, id = "H55S1-REQ-004")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS thrust: 10,125 lbf" (10125 lbf = 45038.2 N)
        #[sysml::attr(unit = "N", default = 45038.2)]
        pub dps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS specific impulse: 311 s"
        #[sysml::attr(unit = "s", default = 311.0)]
        pub dps_isp: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS delta-V: 8,100 ft/s" (8100 ft/s = 2468.88 m/s)
        #[sysml::attr(unit = "m/s", default = 2468.88)]
        pub dps_delta_v: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS propellant mass: 18,000 lb" (18000 lb = 8164.66 kg)
        #[sysml::attr(unit = "kg", default = 8164.66)]
        pub dps_propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "Mass including propellant: 22,783 lb" (22783 lb = 10334.20 kg)
        #[sysml::attr(unit = "kg", default = 10334.20)]
        pub mass_with_propellant: Quantity<f64>,
    }

    /// Lunar module ascent stage (ascent engine, crew cabin and batteries).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N)
        #[sysml::attr(unit = "N", default = 15568.8)]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS specific impulse: 311 isp"
        #[sysml::attr(unit = "s", default = 311.0)]
        pub aps_isp: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS delta-V: 7,280 ft/s" (7280 ft/s = 2218.94 m/s)
        #[sysml::attr(unit = "m/s", default = 2218.94)]
        pub aps_delta_v: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS propellant mass: 5,187 lb" (5187 lb = 2352.78 kg)
        #[sysml::attr(unit = "kg", default = 2352.78)]
        pub aps_propellant_mass: Quantity<f64>,
        #[sysml::part(mult = "2")]
        pub batteries: [LmBattery; 2],
    }

    /// Command module (crew compartment and heat shield). Abstract base for the CM units.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 141): "Crew: 3"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub crew: f64,
        /// Source: Apollo command and service module › Development history › Specifications (line 141): "Mass: 12250 lb" (12250 lb = 5556.51 kg)
        #[sysml::attr(unit = "kg", default = 5556.51)]
        pub mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 141): "Length: 11.4 ft" (11.4 ft = 3.4747 m)
        #[sysml::attr(unit = "m", default = 3.4747)]
        pub length: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 141): "Diameter: 12.8 ft" (12.8 ft = 3.9014 m)
        #[sysml::attr(unit = "m", default = 3.9014)]
        pub diameter: Quantity<f64>,
    }

    /// Service module (propulsion, fuel cells, oxygen). Abstract base for the SM units.
    #[sysml::part(abstract)]
    #[sysml::satisfy(req = LunarOrbitFuelCellReq, id = "H55S1-REQ-002")]
    #[sysml::satisfy(req = OxygenTankFractionReq, id = "H55S1-REQ-005")]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91188.5 N)
        #[sysml::attr(unit = "N", default = 91188.5)]
        pub sps_thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(unit = "s", default = 314.0)]
        pub sps_isp: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Service Propulsion (SPS) engine mass: 6600 lb" (6600 lb = 2993.71 kg)
        #[sysml::attr(unit = "kg", default = 2993.71)]
        pub sps_engine_mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Spacecraft delta-v: 9200 ft/s" (9200 ft/s = 2804.16 m/s)
        #[sysml::attr(unit = "m/s", default = 2804.16)]
        pub csm_delta_v: Quantity<f64>,
        #[sysml::part(mult = "3")]
        pub fuel_cells: [FuelCell; 3],
        #[sysml::part(mult = "2")]
        pub oxygen_tanks: [OxygenTank; 2],
    }

    /// Lunar module (descent and ascent stages). Abstract base for the LM units.
    #[sysml::part(abstract)]
    #[sysml::satisfy(req = LunarSurfaceStayReq, id = "H55S1-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Crew: 2"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub crew: f64,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Mass, dry: 4740 lb" (4740 lb = 2150.03 kg)
        #[sysml::attr(unit = "kg", default = 2150.03)]
        pub dry_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Mass, gross: 10300 lb" (10300 lb = 4672.00 kg)
        #[sysml::attr(unit = "kg", default = 4672.00)]
        pub gross_mass: Quantity<f64>,
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
    }

    /// Command module of CSM-107 Columbia (Apollo 11).
    #[sysml::part]
    #[sysml::specializes(CommandModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModuleColumbia {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::port]
        pub life_in: Conjugated<LifeSupportPort>,
    }

    /// Service module of CSM-107 Columbia (Apollo 11).
    #[sysml::part]
    #[sysml::specializes(ServiceModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModuleColumbia {
        #[sysml::port]
        pub power_out: PowerPort,
        #[sysml::port]
        pub life_out: LifeSupportPort,
    }

    /// Lunar module LM-5 Eagle (Apollo 11).
    #[sysml::part]
    #[sysml::specializes(LunarModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModuleEagle {}

    /// Command module of CSM-109 Odyssey (Apollo 13).
    #[sysml::part]
    #[sysml::specializes(CommandModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModuleOdyssey {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::port]
        pub life_in: Conjugated<LifeSupportPort>,
    }

    /// Service module of CSM-109 Odyssey (Apollo 13).
    #[sysml::part]
    #[sysml::specializes(ServiceModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModuleOdyssey {
        #[sysml::port]
        pub power_out: PowerPort,
        #[sysml::port]
        pub life_out: LifeSupportPort,
    }

    /// Lunar module LM-7 Aquarius (Apollo 13).
    #[sysml::part]
    #[sysml::specializes(LunarModule)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModuleAquarius {}

    /// Apollo 11 spacecraft: CSM-107 Columbia plus LM-5 Eagle.
    #[sysml::part]
    #[sysml::connect(interface = PowerLink, name = "a11Power", from = service_module.power_out, to = command_module.power_in)]
    #[sysml::connect(interface = LifeSupportLink, name = "a11LifeSupport", from = service_module.life_out, to = command_module.life_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Spacecraft {
        #[sysml::part]
        pub command_module: CommandModuleColumbia,
        #[sysml::part]
        pub service_module: ServiceModuleColumbia,
        #[sysml::part]
        pub lunar_module: LunarModuleEagle,
    }

    /// Apollo 13 spacecraft: CSM-109 Odyssey plus LM-7 Aquarius.
    #[sysml::part]
    #[sysml::connect(interface = PowerLink, name = "a13Power", from = service_module.power_out, to = command_module.power_in)]
    #[sysml::connect(interface = LifeSupportLink, name = "a13LifeSupport", from = service_module.life_out, to = command_module.life_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Spacecraft {
        #[sysml::part]
        pub command_module: CommandModuleOdyssey,
        #[sysml::part]
        pub service_module: ServiceModuleOdyssey,
        #[sysml::part]
        pub lunar_module: LunarModuleAquarius,
    }
}
/// STEP 1 of 4 — Layer 1 (`H55s1ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55s1ApolloTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power delivered from the service module fuel cells to the command module.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerFeed {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "V", default = 30.0)]
        pub voltage: Quantity<f64>,
    }

    /// Oxygen and water delivered from the service module to the command module.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct LifeSupportFeed {
        #[sysml::attr(unit = "kg", tbd_value = "no single consumable mass is stated for this interface; per-tank masses are on OxygenTank")]
        pub consumable_mass: Quantity<f64>,
    }

    /// Directed electrical output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub feed: PowerFeed,
    }

    /// Directed oxygen and water output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct LifeSupportPort {
        #[sysml::out_item]
        pub feed: LifeSupportFeed,
    }

    /// Typed interface carrying electrical power.
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// Typed interface carrying oxygen and water.
    #[sysml::interface]
    pub struct LifeSupportLink {
        #[sysml::end]
        pub source: LifeSupportPort,
        #[sysml::end]
        pub sink: Conjugated<LifeSupportPort>,
    }
}
