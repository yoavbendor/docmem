/// STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boats.
#[sysml::package(name = "TypeViiUboatContext", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Type VII context: the two modelled boat instances.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub u47: U47,
        #[sysml::part]
        pub u96: U96,
    }
}
//! `TypeViiUboat` system model, scaffolded by `rsysdsl new`.
//!
//! Layered structure (keep it this way as the model grows):
//! 1. `TypeViiUboatTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `TypeViiUboatRequirements` - requirements with document provenance.
//! 3. `TypeViiUboatSubsystems`   - reusable part definitions (the "boxes"); each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `TypeViiUboatContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! A package may only use elements from packages listed above it. Using types (ports, items)
//! needs `#[sysml::import("<Package>::*")]` (SysML side) AND `use super::<module>::*;` (Rust side);
//! `#[sysml::satisfy]` of a requirement in another package needs only the Rust `use`.
//!
//! Verify after every change (`rsysdsl` = `cargo install --path crates/sysml-cli` in the rsysdsl
//! repo, or run it there as `cargo run -q -p sysml-cli -- ...`):
//! ```text
//! cargo test            # run inside this crate's directory
//! cargo run -q --bin emit-type-vii-uboat -- -o target/type_vii_uboat.sysml --omit-std
//! rsysdsl audit --files target/type_vii_uboat.sysml --stdlib --strict --pretty
//! rsysdsl lint --files target/type_vii_uboat.sysml --strict --format markdown
//! rsysdsl tbd --files target/type_vii_uboat.sysml --format markdown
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
        assert!(sysml.contains("package TypeViiUboatContext"));

        let audit = audit_model_with_stdlib("type_vii_uboat", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "type_vii_uboat audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("type_vii_uboat", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn every_tbd_has_a_reason() {
        for t in sysml_emit::collect_tbd_ledger(&build_model()) {
            assert!(!t.reason.trim().is_empty(), "TBD without a reason: {t:#?}");
        }
    }
}
/// STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    #[sysml::requirement(id = "REQ-VII-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots\"")]
    #[sysml::require_constraint(measured_snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedReq {
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots" (converted 6 kn x 0.514444 m/s per kn). Conflict: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145) gives 8 kn.
        #[sysml::attr(unit = "m/s", default = 3.0867)]
        pub max_snorkel_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_snorkel_speed: Quantity<f64>,
    }

    #[sysml::requirement(id = "REQ-VII-002")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 11): \"The boat was capable of operating at depths of up to 230 m.\"")]
    #[sysml::require_constraint(limit_depth <= measured_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthReq {
        /// Source: German submarine U-47 (1938) › Design (line 11): "capable of operating at depths of up to 230 m"
        #[sysml::attr(unit = "m", default = 230.0)]
        pub limit_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_depth: Quantity<f64>,
    }

    #[sysml::requirement(id = "REQ-VII-003")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): \"diving depth increased by 20%\"")]
    #[sysml::require_constraint(limit_gain <= measured_gain)]
    #[derive(Debug, Clone, Copy)]
    pub struct DepthGainReq {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "diving depth increased by 20%"
        #[sysml::attr(dimensionless, default = 0.2)]
        pub limit_gain: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_gain: Quantity<f64>,
    }
}
/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints and boat instances.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Pressure hull (outer hull is the pressure hull on Type VII).
    #[sysml::part]
    #[sysml::satisfy(req = OperatingDepthReq, id = "REQ-VII-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Source: German submarine U-47 (1938) › Design (line 11): "capable of operating at depths of up to 230 m"
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
    }

    /// Snorkel mast and head valve for diesel running at periscope depth.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedReq, id = "REQ-VII-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: AirPort,
    }

    /// Diesel engine (surface propulsion and battery charging).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::attr(unit = "W", tbd_value = "per-engine rating is not stated; the 2800 to 3200 PS figure is the boat total (see TypeViiBoat.diesel_total_power)")]
        pub power_max: Quantity<f64>,
        #[sysml::port]
        pub air_in: Conjugated<AirPort>,
    }

    /// Electric motor for submerged propulsion. The value is the combined rating of the two motors.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::attr(unit = "W", tbd_value = "per-motor rating is not stated; the 750 PS figure is the pair total (see TypeViiBoat.motor_total_power)")]
        pub total_power: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<ElectricPowerPort>,
    }

    /// Submarine battery feeding the electric motors.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        #[sysml::attr(unit = "J", tbd_value = "battery capacity is not stated in the Type VII sources")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub power_out: ElectricPowerPort,
    }

    /// 53.3 cm bow or stern torpedo tube.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: German submarine U-47 (1938) › Design (line 11): "five 53.3 cm torpedo tubes"
        #[sysml::attr(unit = "m", default = 0.533)]
        pub bore: Quantity<f64>,
        #[sysml::port]
        pub torpedo_in: Conjugated<TorpedoPort>,
    }

    /// G7a(TI) steam torpedo.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "7163 mm"
        #[sysml::attr(unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        #[sysml::port]
        pub torpedo_out: TorpedoPort,
    }

    /// G7e electric torpedo (TIIIa variant figures).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo › G7e(TIII) (line 21): "The TIIIa had a range of 7500 m"
        #[sysml::attr(unit = "m", default = 7500.0)]
        pub max_run_distance: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 deck gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun88 {
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub mass: Quantity<f64>,
    }

    /// Shared Type VII boat hardware: hull, diesels, motors, battery, snorkel, tubes, torpedoes, deck gun.
    #[sysml::part(abstract)]
    #[sysml::connect(interface = ElectricPowerLink, name = "batteryToMotor", from = battery.power_out, to = motor[0].power_in)]
    #[sysml::connect(interface = AirIntakeLink, name = "snorkelToDiesel", from = snorkel.air_out, to = diesel[0].air_in)]
    #[sysml::connect(interface = TorpedoLoadLink, name = "g7aToTube", from = g7a.torpedo_out, to = tube[0].torpedo_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a draught of 4.74 m"
        #[sysml::attr(unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "producing a total of 2800 to 3200 PS" (lower bound, converted 2800 PS x 735.499 W/PS)
        #[sysml::attr(unit = "W", default = 2059397.2)]
        pub diesel_total_power: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS" (converted 750 PS x 735.499 W/PS)
        #[sysml::attr(unit = "W", default = 551624.25)]
        pub motor_total_power: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant")]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant")]
        pub pressure_hull_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant")]
        pub height: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by variant")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by variant")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by variant")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by variant")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::part]
        pub hull: PressureHull,
        #[sysml::part(mult = "2")]
        pub diesel: [DieselEngine; 2],
        #[sysml::part(mult = "2")]
        pub motor: [ElectricMotor; 2],
        #[sysml::part]
        pub battery: Battery,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part(mult = "5")]
        pub tube: [TorpedoTube; 5],
        #[sysml::part]
        pub g7a: G7aTorpedo,
        #[sysml::part]
        pub g7e: G7eTorpedo,
        #[sysml::part]
        pub deck_gun: DeckGun88,
    }

    /// Type VIIB class: saddle tanks carry fuel, and the hull is longer than the VIIA.
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "saddle tanks with 40 t of fuel"
        #[sysml::attr(unit = "kg", default = 40000.0)]
        pub saddle_tank_fuel: Quantity<f64>,
    }

    /// Type VIIC class: standard 18.5 mm pressure-hull plate (the VIIC/41 variant raised it to 21 mm for +20% diving depth).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[sysml::satisfy(req = DepthGainReq, id = "REQ-VII-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "By increasing the thickness of the hull from 18.5 mm to 21 mm"
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub hull_plate_thickness: Quantity<f64>,
    }

    /// U-47, a Type VIIB boat (Germaniawerft yard no. 582, commissioned 17 Dec 1938 under Günther Prien).
    /// Service record: sank 31 enemy vessels and disappeared in March 1941. Source: German submarine U-47 (1938) (line 3): "she sank a total of 31 enemy vessels".
    /// Provenance: German submarine U-47 (1938) › Design (line 11); › Service history › First patrol (line 21).
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "a total length of 66.50 m"
        #[sysml::attr(redefines = "length", unit = "m", default = 66.5)]
        pub length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a pressure hull length of 48.80 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 48.8)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a height of 9.50 m"
        #[sysml::attr(redefines = "height", unit = "m", default = 9.5)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "displacement of 753 t when at the surface" (converted t to kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "857 t while submerged" (converted t to kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "maximum surface speed of 17.9 kn" (converted 17.9 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.2086)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (converted 8 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.1156)]
        pub max_submerged_speed: Quantity<f64>,
    }

    /// U-96, a Type VIIC boat (Germaniawerft yard no. 601, commissioned 14 Sep 1940 under Lehmann-Willenbrock).
    /// Provenance: German submarine U-96 (1940) › Design (line 9); › Service history.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "a total length of 67.10 m"
        #[sysml::attr(redefines = "length", unit = "m", default = 67.1)]
        pub length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 50.5)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a height of 9.60 m"
        #[sysml::attr(redefines = "height", unit = "m", default = 9.6)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "displacement of 769 t when at the surface" (converted t to kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged" (converted t to kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "maximum surface speed of 17.7 kn" (converted 17.7 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.1057)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (converted 7.6 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.9098)]
        pub max_submerged_speed: Quantity<f64>,
    }
}
/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power delivered from the battery to an electric motor.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPower {
        #[sysml::attr(unit = "W", tbd_value = "electrical power per battery-to-motor link is not stated in the Type VII sources")]
        pub power: Quantity<f64>,
    }

    /// Air drawn into the boat through the snorkel head valve.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirFlow {
        #[sysml::attr(unit = "Pa", tbd_value = "snorkel intake vacuum is described qualitatively only in the sources")]
        pub pressure: Quantity<f64>,
    }

    /// Torpedo load carried through a torpedo tube.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoRound {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Diameter: 533.4 mm"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
    }

    /// Electrical power output port (battery to motor).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub power: ElectricPower,
    }

    /// Air output port (snorkel head to diesel intake).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirPort {
        #[sysml::out_item]
        pub air: AirFlow,
    }

    /// Torpedo output port (torpedo to tube).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoPort {
        #[sysml::out_item]
        pub torpedo: TorpedoRound,
    }

    /// Abstract parent of all Type VII channels.
    #[sysml::interface(abstract)]
    pub struct TypeViiUboatChannel {}

    /// Battery-to-motor electrical link.
    #[sysml::interface]
    #[sysml::specializes(TypeViiUboatChannel)]
    pub struct ElectricPowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }

    /// Snorkel-to-diesel air intake link.
    #[sysml::interface]
    #[sysml::specializes(TypeViiUboatChannel)]
    pub struct AirIntakeLink {
        #[sysml::end]
        pub source: AirPort,
        #[sysml::end]
        pub sink: Conjugated<AirPort>,
    }

    /// Torpedo-to-tube loading link.
    #[sysml::interface]
    #[sysml::specializes(TypeViiUboatChannel)]
    pub struct TorpedoLoadLink {
        #[sysml::end]
        pub source: TorpedoPort,
        #[sysml::end]
        pub sink: Conjugated<TorpedoPort>,
    }
}
