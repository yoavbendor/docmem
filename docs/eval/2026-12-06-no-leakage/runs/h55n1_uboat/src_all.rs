/// STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boats.
#[sysml::package(name = "TypeViiUboatContext", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level context: the two modelled Type VII boats.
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

    /// Diving depth limit stated for the Type VII boats.
    #[sysml::requirement(id = "REQ-HUL-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 11): \"The boat was capable of operating at depths of up to 230 m.\"")]
    #[sysml::require_constraint(max_depth <= measured_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingDepthReq {
        /// Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(default = 230.0, unit = "m")]
        pub max_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_depth: Quantity<f64>,
    }

    /// Snorkel speed limit with the snorkel raised.
    #[sysml::requirement(id = "REQ-SNK-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.\"")]
    #[sysml::require_constraint(measured_speed <= max_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedReq {
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube." (6 kn converted to m/s at 0.514444 m/s per kn)
        #[sysml::attr(default = 3.087, unit = "m/s")]
        pub max_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_speed: Quantity<f64>,
    }
}
/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): Type VII hardware, classes and boat instances.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Single-hull pressure hull (outer hull is the pressure hull).
    /// Provenance: Type VII submarine › Design (line 11)
    #[sysml::part]
    #[sysml::satisfy(req = DivingDepthReq, id = "REQ-HUL-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        #[sysml::attr(unit = "m", tbd_value = "varies by class: VIIC value set on TypeViiC; VIIB thickness not stated in the KB")]
        pub hull_thickness: Quantity<f64>,
    }

    /// Diesel engine for surface propulsion and battery charging.
    /// KB gives 2800 to 3200 PS total for the pair of diesels, not per engine.
    /// Provenance: German submarine U-47 (1938) › Design (line 11)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::attr(unit = "W", tbd_value = "per-engine power not stated: KB gives 2800 PS total for the pair")]
        pub power_min: Quantity<f64>,
        #[sysml::attr(unit = "W", tbd_value = "per-engine power not stated: KB gives 3200 PS total for the pair")]
        pub power_max: Quantity<f64>,
        #[sysml::port]
        pub shaft_out: ShaftPowerPort,
        #[sysml::port]
        pub air_in: Conjugated<AirSupplyPort>,
    }

    /// Double-acting electric motor for submerged propulsion.
    /// KB gives 750 PS total for the pair of motors, not per motor.
    /// Provenance: German submarine U-47 (1938) › Design (line 11)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::attr(unit = "W", tbd_value = "per-motor power not stated: KB gives 750 PS total for the pair")]
        pub power: Quantity<f64>,
        #[sysml::port]
        pub shaft_out: ShaftPowerPort,
    }

    /// Storage batteries feeding the electric motors.
    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout (line 123)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        #[sysml::attr(unit = "J", tbd_value = "capacity not stated in any Type VII source in the KB")]
        pub capacity: Quantity<f64>,
    }

    /// Retractable snorkel supplying combustion air to the diesels at periscope depth.
    /// Provenance: Type VII submarine › Design (line 11); U-boat › World War II › Schnorkel (line 145)
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedReq, id = "REQ-SNK-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: AirSupplyPort,
    }

    /// Bow or stern 53.3 cm torpedo tube.
    /// Provenance: Type VII submarine › Armament (line 21)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 21): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes."
        #[sysml::attr(unit = "m", default = 0.533)]
        pub diameter: Quantity<f64>,
    }

    /// Abstract torpedo carried by the Type VII boats.
    /// Provenance: G7e torpedo (line 3)
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct Torpedo {
        /// Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length."
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "length varies by variant: set on each torpedo")]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "running distance varies by variant and speed: set on each torpedo")]
        pub running_distance: Quantity<f64>,
    }

    /// Steam (wet-heater) torpedo G7a(TI). Standard issue; used mainly at night on U-boats.
    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo (line 97)
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(redefines = "length", unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Max running distance: 12000 m (30 kn) / 7500 m (40 kn) / 5000 m (44 kn)" (7500 m is the 40 kn setting)
        #[sysml::attr(redefines = "runningDistance", unit = "m", default = 7500.0)]
        pub running_distance: Quantity<f64>,
    }

    /// Electric torpedo G7e (TII / TIII).
    /// Provenance: G7e torpedo (line 3)
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length."
        #[sysml::attr(redefines = "length", unit = "m", default = 7.2)]
        pub length: Quantity<f64>,
        /// Source: G7e torpedo (line 3): "Range for the TIII was the same as the TII, at 5000 m." (TIIIa reached 7500 m)
        #[sysml::attr(redefines = "runningDistance", unit = "m", default = 5000.0)]
        pub running_distance: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 quick-firing deck gun.
    /// Provenance: 8.8 cm SK C/35 naval gun › Description (line 7)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "had an overall length of 3.985 m"
        #[sysml::attr(unit = "m", default = 3.985)]
        pub length: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "A 2.82 kg propellent charge produced muzzle velocity of 700 m/s"
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › History › Naval guns (line 25): "with a nominal ammunition allowance of 220 rounds"
        #[sysml::attr(dimensionless, default = 220.0)]
        pub ammunition_allowance: f64,
    }

    /// Shared Type VII hardware (abstract class of the Type VII boats).
    /// Provenance: Type VII submarine › Armament (line 21)
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        #[sysml::attr(unit = "kg", tbd_value = "class value, varies by boat: set on each boat instance")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "class value, varies by boat: set on each boat instance")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "class value, varies by boat: set on each boat instance")]
        pub total_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "class value, varies by boat: set on each boat instance")]
        pub pressure_hull_length: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "class value, varies by boat: set on each boat instance")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "class value, varies by boat: set on each boat instance")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part(mult = "2")]
        pub diesel: [DieselEngine; 2],
        #[sysml::part(mult = "2")]
        pub motor: [ElectricMotor; 2],
        #[sysml::part]
        pub battery: Battery,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part(mult = "4")]
        pub bow_tube: [TorpedoTube; 4],
        #[sysml::part]
        pub stern_tube: TorpedoTube,
        #[sysml::part]
        pub g7a: G7aTorpedo,
        #[sysml::part]
        pub g7e: G7eTorpedo,
        #[sysml::part]
        pub deck_gun: DeckGun,
    }

    /// Type VIIB class (larger range via saddle tanks, rudder behind each propeller).
    /// Provenance: Type VII submarine › Subclasses › Type VIIB (line 39)
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "saddle tanks with 40 t of fuel added 2500 nmi of range at 10 kn"
        #[sysml::attr(unit = "kg", default = 40000.0)]
        pub saddle_tank_fuel: Quantity<f64>,
    }

    /// Type VIIC class (sonar-space enlarged Type VII; sonar was not installed on any Type VII).
    /// Provenance: Type VII submarine › Subclasses › Type VIIC (line 47)
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "A full frame section of 0.6 m was added in the control room to provide space for a sonar room"
        #[sysml::attr(unit = "m", default = 0.6)]
        pub sonar_frame_section: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "By increasing the thickness of the hull from 18.5 mm to 21 mm mm, diving depth increased by 20%." (18.5 mm is the VIIC hull before the VIIC/41 change)
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub hull_thickness: Quantity<f64>,
    }

    /// Boat instance U-47, a Type VIIB. Built by Friedrich Krupp Germaniawerft in Kiel (yard number 582), laid down 25 February 1937, commissioned 17 December 1938 into the 7th U-boat Flotilla.
    /// Armament (article Design, line 11): four bow and one stern 53.3 cm tube, fourteen torpedoes, one 8.8 cm SK C/35, one 2 cm C/30 AA gun, 220 rounds. Complement 44 to 60.
    /// Fate (article line 3): sank 31 enemy vessels; disappeared March 1941 with 45 crew presumed dead.
    /// Provenance: German submarine U-47 (1938) (line 3)
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "857 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "She had a total length of 66.50 m"
        #[sysml::attr(redefines = "totalLength", unit = "m", default = 66.5)]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a pressure hull length of 48.80 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 48.8)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum surface speed of 17.9 kn" (converted at 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.209)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (converted at 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.116)]
        pub max_submerged_speed: Quantity<f64>,
    }

    /// Boat instance U-96, a Type VIIC. Built by Germaniawerft in Kiel (yard number 601), keel laid 16 September 1939, commissioned 14 September 1940 under Heinrich Lehmann-Willenbrock.
    /// Armament (article Design, line 9): five 53.3 cm tubes (four bow, one stern), fourteen torpedoes, one 8.8 cm SK C/35, 220 rounds, one 2 cm C/30 AA gun. Complement 44 to 60.
    /// Fate (article line 3): eleven patrols, 27 ships sunk; sunk by US bombs in the Wilhelmshaven pens on 30 March 1945.
    /// Provenance: German submarine U-96 (1940) › Design (line 9)
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m"
        #[sysml::attr(redefines = "totalLength", unit = "m", default = 67.1)]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 50.5)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum surface speed of 17.7 kn" (converted at 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.106)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (converted at 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.910)]
        pub max_submerged_speed: Quantity<f64>,
    }
}
/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Shaft power handed from a prime mover (diesel engine or electric motor) to a propeller shaft.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPowerSignal {
        #[sysml::attr(unit = "W", tbd_value = "skeleton: shaft power is a fill-phase value")]
        pub power: Quantity<f64>,
    }

    /// Combustion air supplied to the diesel engines (snorkel mast or hull air intake).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirSupplySignal {
        #[sysml::attr(unit = "m/s", tbd_value = "skeleton: KB gives no air flow figure")]
        pub flow_velocity: Quantity<f64>,
    }

    /// Shaft power output port (connect to `Conjugated<ShaftPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPowerPort {
        #[sysml::out_item]
        pub shaft: ShaftPowerSignal,
    }

    /// Combustion air output port (connect to `Conjugated<AirSupplyPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirSupplyPort {
        #[sysml::out_item]
        pub air: AirSupplySignal,
    }

    /// Typed interface carrying shaft power from a prime mover to the propeller shaft.
    #[sysml::interface]
    pub struct ShaftLink {
        #[sysml::end]
        pub source: ShaftPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ShaftPowerPort>,
    }

    /// Typed interface carrying combustion air from the snorkel to a diesel engine.
    #[sysml::interface]
    pub struct AirLink {
        #[sysml::end]
        pub source: AirSupplyPort,
        #[sysml::end]
        pub sink: Conjugated<AirSupplyPort>,
    }
}
