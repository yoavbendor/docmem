/// STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::requirements::*;
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level OreSat product line context: the three satellite variants.
    #[sysml::part]
    #[sysml::satisfy(req = StructureScalingReq, id = "OSB-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatBusSystem {
        #[sysml::part]
        pub oresat0: OreSat0,
        #[sysml::part]
        pub oresat05: OreSat05,
        #[sysml::part]
        pub oresat1: OreSat1,
    }
}
//! `OresatBus` system model, scaffolded by `rsysdsl new`.
//!
//! Layered structure (keep it this way as the model grows):
//! 1. `OresatBusTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `OresatBusRequirements` - requirements with document provenance.
//! 3. `OresatBusSubsystems`   - reusable part definitions (the "boxes"); each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `OresatBusContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! A package may only use elements from packages listed above it. Using types (ports, items)
//! needs `#[sysml::import("<Package>::*")]` (SysML side) AND `use super::<module>::*;` (Rust side);
//! `#[sysml::satisfy]` of a requirement in another package needs only the Rust `use`.
//!
//! Verify after every change (`rsysdsl` = `cargo install --path crates/sysml-cli` in the rsysdsl
//! repo, or run it there as `cargo run -q -p sysml-cli -- ...`):
//! ```text
//! cargo test            # run inside this crate's directory
//! cargo run -q --bin emit-oresat-bus -- -o target/oresat_bus.sysml --omit-std
//! rsysdsl audit --files target/oresat_bus.sysml --stdlib --strict --pretty
//! rsysdsl lint --files target/oresat_bus.sysml --strict --format markdown
//! rsysdsl tbd --files target/oresat_bus.sysml --format markdown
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
        assert!(sysml.contains("package OresatBusContext"));

        let audit = audit_model_with_stdlib("oresat_bus", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "oresat_bus audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("oresat_bus", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn every_tbd_has_a_reason() {
        for t in sysml_emit::collect_tbd_ledger(&build_model()) {
            assert!(!t.reason.trim().is_empty(), "TBD without a reason: {t:#?}");
        }
    }
}
/// STEP 2 of 4 — Layer 2 (`OresatBusRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "OresatBusRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Structure scaling limit from the OreSat bus description.
    #[sysml::requirement(id = "OSB-REQ-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"can be scaled from 1U to 3U\"")]
    #[sysml::require_constraint(measured_structure_units <= max_structure_units)]
    #[derive(Debug, Clone, Copy)]
    pub struct StructureScalingReq {
        /// Source: OreSat bus subsystems (line 67): "can be scaled from 1U to 3U"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub max_structure_units: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_structure_units: f64,
    }
}
/// STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable subsystem blueprints and satellite variants.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Battery pack: cells in series.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryPack {
        /// Source: OreSat bus subsystems (line 67): "Each pack is 2 Lithium Ion 18650 cells in series"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub cells_in_series: f64,
        /// Source: THANK YOU (line 154): "2x 2S1P packs of 18650 Li Ion cells (2x 7.2Vnom @ 2.6 Ah = 38 Wh of storage)" (2.6 Ah = 9360 A*s)
        #[sysml::attr(default = 9360.0, custom_unit = "2.6 Ah stated in source, converted to A*s (not a listed SI unit)", unit = "A*s")]
        pub pack_capacity: Quantity<f64>,
    }

    /// Battery card with two independent packs.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(default = 7.2, unit = "V")]
        pub nominal_voltage: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh" (5.2 Ah x 3600 s/h = 18720 A*s)
        #[sysml::attr(default = 18720.0, custom_unit = "5.2 Ah stated in source, converted to A*s (not a listed SI unit)", unit = "A*s")]
        pub capacity: Quantity<f64>,
        #[sysml::part(mult = "2")]
        pub pack: [BatteryPack; 2],
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// C3 onboard computer card.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Card {
        /// Source: OreSat bus subsystems (line 67): "ARM Cortex M4 on board computer, 16 GB eMMC memory" (16 GB = 16000000000 B)
        #[sysml::attr(default = 16000000000.0, custom_unit = "storage stated in GB; SI byte used (not a listed SI unit)", unit = "B")]
        pub emmc_capacity: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::port]
        pub can_out: CanPort,
    }

    /// Reaction wheel (one of four).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {}

    /// Magnetorquer (one of three).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetorquer {}

    /// Attitude control card.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AcsCard {
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        #[sysml::part(mult = "3")]
        pub magnetorquer: [Magnetorquer; 3],
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// Magnetometer on an end cap.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// End cap board on the +Z / -Z faces.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        #[sysml::part(mult = "2")]
        pub magnetometer: [Magnetometer; 2],
    }

    /// Solar module on one structure face.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun."
        #[sysml::attr(default = 2.0, unit = "W")]
        pub power_per_module: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "Each module has two 30% efficient GaAs solar cells"
        #[sysml::attr(default = 0.30, dimensionless)]
        pub cell_efficiency: f64,
    }

    /// Abstract OreSat satellite: shared bus structure of every variant.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatSatellite {
        #[sysml::attr(dimensionless, tbd_value = "varies by model")]
        pub structure_units: f64,
        #[sysml::attr(unit = "m", tbd_value = "varies by model")]
        pub orbit_altitude: Quantity<f64>,
    }

    /// OreSat0: 1U flight-heritage satellite.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::satisfy(req = StructureScalingReq, id = "OSB-REQ-001")]
    #[sysml::connect(interface = PowerLink, name = "batteryToC3", from = battery.power_out, to = c3.power_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0 {
        /// Source: OreSat0 (line 1): "a 1U CubeSat"
        #[sysml::attr(redefines = "structureUnits", default = 1.0, dimensionless)]
        pub structure_units: f64,
        /// Source: OreSat0 (line 1): "a 525 km sun synchronous low earth orbit" (525 km = 525000 m)
        #[sysml::attr(redefines = "orbitAltitude", default = 525000.0, unit = "m")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub c3: C3Card,
        /// Source: OreSat bus subsystems (line 67): "That's 4 boards for a 1U"
        #[sysml::part(mult = "4")]
        pub solar: [SolarModule; 4],
    }

    /// OreSat0.5: 2U technology-demonstration satellite.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::connect(interface = PowerLink, name = "batteryToC3", from = battery.power_out, to = c3.power_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAcs", from = c3.can_out, to = acs.can_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05 {
        /// Source: OreSat0.5 (line 1): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(redefines = "structureUnits", default = 2.0, dimensionless)]
        pub structure_units: f64,
        /// Source: OreSat0.5 (line 1): "deployed into a 510 km sun synchronous low earth orbit" (510 km = 510000 m)
        #[sysml::attr(redefines = "orbitAltitude", default = 510000.0, unit = "m")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub acs: AcsCard,
    }

    /// OreSat1: 2U flagship satellite.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::connect(interface = PowerLink, name = "batteryToC3", from = battery.power_out, to = c3.power_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAcs", from = c3.can_out, to = acs.can_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1 {
        /// Source: OreSat (line 1): "OreSat is a 2U CubeSat"
        #[sysml::attr(redefines = "structureUnits", default = 2.0, dimensionless)]
        pub structure_units: f64,
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", tbd_value = "OreSat1 orbit altitude not stated in the sources (only 'low earth orbit')")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part(mult = "2")]
        pub endcap: [EndCap; 2],
    }
}
/// STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Abstract parent of the OreSat bus channels.
    #[sysml::interface(abstract)]
    pub struct OresatBusChannel {}

    /// Power transferred over the OreSat power domain.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerFlow {
        #[sysml::attr(unit = "W", tbd_value = "no power-domain rating stated in the sources")]
        pub power: Quantity<f64>,
    }

    /// CAN bus traffic carried between the C3 computer and the cards.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanBusSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "CAN bit rate not stated in the sources")]
        pub bit_rate: Quantity<f64>,
    }

    /// Power output port (connect to `Conjugated<PowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub flow: PowerFlow,
    }

    /// CAN bus port (connect to `Conjugated<CanPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub frame: CanBusSignal,
    }

    /// Power link between a source card and a consuming card.
    #[sysml::interface]
    #[sysml::specializes(OresatBusChannel)]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// CAN bus link between the C3 computer and a card.
    #[sysml::interface]
    #[sysml::specializes(OresatBusChannel)]
    pub struct CanBusLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }
}
