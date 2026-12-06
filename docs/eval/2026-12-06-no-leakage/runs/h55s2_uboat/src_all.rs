/// STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boats.
#[sysml::package(name = "TypeViiUboatContext", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
#[sysml::import("TypeViiUboatRequirements::*")]
pub mod context {
    use super::requirements::*;
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Type VII product-line context: the U-47 and U-96 instances.
    #[sysml::part]
    #[sysml::satisfy(req = AngloGermanTonnageReq, id = "REQ-AGN-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub u_47: U47,
        #[sysml::part]
        pub u_96: U96,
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

    /// Type VIIB design requirement: a smaller turning circle (one of four formulated requirements).
    #[sysml::requirement(id = "REQ-VIIB-001")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIB (line 37): Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.")]
    #[sysml::require_constraint(measured_turning_circle <= max_turning_circle)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBTurningCircleReq {
        /// LIMIT: the sources name the aim (a smaller turning circle) but give no numeric limit.
        #[sysml::attr(unit = "m", tbd_value = "no numeric turning-circle limit in the sources read; the sources state only the aim")]
        pub max_turning_circle: Quantity<f64>,
        /// EVIDENCE: no default; a verification case supplies it.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_turning_circle: Quantity<f64>,
    }

    /// Anglo-German Naval Agreement: total U-boat tonnage limit relative to British submarine tonnage.
    #[sysml::requirement(id = "REQ-AGN-001")]
    #[sysml::rationale("Source: Type VII submarine › Design (line 11): Germany promised to limit the total tonnage of German U-boats to 45% of total tonnage of British submarines.")]
    #[sysml::require_constraint(measured_tonnage_ratio <= max_tonnage_ratio)]
    #[derive(Debug, Clone, Copy)]
    pub struct AngloGermanTonnageReq {
        /// LIMIT: 45% of British submarine tonnage, as a dimensionless ratio.
        /// Source: Type VII submarine › Design (line 11): "Germany promised to limit the total tonnage of German U-boats to 45% of total tonnage of British submarines."
        #[sysml::attr(default = 0.45, dimensionless)]
        pub max_tonnage_ratio: f64,
        /// EVIDENCE: no default; a fleet tonnage count supplies it.
        #[sysml::attr(dimensionless, evidence)]
        pub measured_tonnage_ratio: f64,
    }

    /// Operating-depth limit of the Type VII boats (U-47 and U-96 both state 230 m).
    #[sysml::requirement(id = "REQ-DEP-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 13): The boat was capable of operating at depths of up to 230 m.")]
    #[sysml::require_constraint(measured_operating_depth <= max_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthReq {
        /// Source: German submarine U-47 (1938) › Design (line 13): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        /// EVIDENCE: no default; a depth test supplies it.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }
}
/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`).
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatRequirements::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Torpedo tube (53.3 cm).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 17): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes."
        #[sysml::attr(unit = "m", default = 0.533)]
        pub caliber: Quantity<f64>,
    }

    /// Quick-firing deck gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: Type VII submarine › Armament (line 17): "The Type VII mounted an 8.8 cm quick-firing deck gun."
        #[sysml::attr(unit = "m", default = 0.088)]
        pub caliber: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › History › Naval guns (line 25): "The SK C/35 was designed for the prototype VIIA boats of 1935 with a nominal ammunition allowance of 220 rounds."
        #[sysml::attr(dimensionless, default = 220.0)]
        pub rounds: f64,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg and had an overall length of 3.985 m" (776 kg)
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub gun_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg and had an overall length of 3.985 m" (3.985 m)
        #[sysml::attr(unit = "m", default = 3.985)]
        pub gun_length: Quantity<f64>,
    }

    /// Anti-aircraft gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AntiAircraftGun {
        /// Source: Type VII submarine › Armament (line 17): "Type VII U-boats received one 2 cm C/30 anti-aircraft gun"
        #[sysml::attr(unit = "m", default = 0.02)]
        pub caliber: Quantity<f64>,
    }

    /// Diesel engine (surfaced propulsion).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::port]
        pub shaft_out: ShaftPowerPort,
    }

    /// Electric motor (submerged propulsion).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::port]
        pub shaft_out: ShaftPowerPort,
    }

    /// Propeller shaft fed by one diesel engine and one electric motor.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct PropellerShaft {
        /// Source: German submarine U-47 (1938) › Design (line 13): "She had two shafts and two 1.23 m propellers."
        #[sysml::attr(unit = "m", default = 1.23)]
        pub propeller_diameter: Quantity<f64>,
        #[sysml::port]
        pub diesel_in: Conjugated<ShaftPowerPort>,
        #[sysml::port]
        pub motor_in: Conjugated<ShaftPowerPort>,
    }

    /// Common Type VII boat (product-line base): shared fit, wiring and per-boat values.
    #[sysml::part(abstract)]
    #[sysml::connect(interface = ShaftPowerLink, name = "dieselEngine1ToShaft1", from = diesel_engine[0].shaft_out, to = propeller_shaft[0].diesel_in)]
    #[sysml::connect(interface = ShaftPowerLink, name = "dieselEngine2ToShaft2", from = diesel_engine[1].shaft_out, to = propeller_shaft[1].diesel_in)]
    #[sysml::connect(interface = ShaftPowerLink, name = "electricMotor1ToShaft1", from = electric_motor[0].shaft_out, to = propeller_shaft[0].motor_in)]
    #[sysml::connect(interface = ShaftPowerLink, name = "electricMotor2ToShaft2", from = electric_motor[1].shaft_out, to = propeller_shaft[1].motor_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        /// Source: German submarine U-47 (1938) › Design (line 13): "The submarine was powered by two Germaniawerft F46 four-stroke, six-cylinder supercharged diesel engines"
        #[sysml::part(mult = "2")]
        pub diesel_engine: [DieselEngine; 2],
        /// Source: German submarine U-47 (1938) › Design (line 13): "two AEG GU 460/8-276 double-acting electric motors"
        #[sysml::part(mult = "2")]
        pub electric_motor: [ElectricMotor; 2],
        /// Source: German submarine U-47 (1938) › Design (line 13): "She had two shafts and two 1.23 m propellers."
        #[sysml::part(mult = "2")]
        pub propeller_shaft: [PropellerShaft; 2],
        /// Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::part(mult = "4")]
        pub bow_torpedo_tube: [TorpedoTube; 4],
        /// Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::part(mult = "1")]
        pub stern_torpedo_tube: [TorpedoTube; 1],
        #[sysml::part]
        pub deck_gun: DeckGun,
        #[sysml::part]
        pub aa_gun: AntiAircraftGun,
        #[sysml::attr(unit = "m", tbd_value = "varies by model: the class page gives no overall length; the per-boat value is on each boat")]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by model: the class page gives no beam; the per-boat value is on each boat")]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by model: the class page gives no draught; the per-boat value is on each boat")]
        pub draught: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by model: the class page gives no surfaced displacement; the per-boat value is on each boat")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by model: the class page gives no submerged displacement; the per-boat value is on each boat")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by model: the class page gives no surface speed; the per-boat value is on each boat")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by model: the class page gives no submerged speed; the per-boat value is on each boat")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by model: the operating depth is stated per boat, not for the class")]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::attr(dimensionless, tbd_value = "varies by model: the torpedo load is stated per boat, not for the class")]
        pub torpedo_load: f64,
        #[sysml::attr(dimensionless, tbd_value = "varies by model: the complement is stated per boat, not for the class")]
        pub complement_min: f64,
        #[sysml::attr(dimensionless, tbd_value = "varies by model: the complement is stated per boat, not for the class")]
        pub complement_max: f64,
        #[sysml::attr(unit = "m", tbd_value = "varies by model: the surfaced range is stated per boat, not for the class")]
        pub surfaced_range: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by model: the submerged range is stated per boat, not for the class")]
        pub submerged_range: Quantity<f64>,
        #[sysml::attr(unit = "W", tbd_value = "varies by model: the diesel power is stated per boat, not for the class")]
        pub diesel_power_min: Quantity<f64>,
        #[sysml::attr(unit = "W", tbd_value = "varies by model: the diesel power is stated per boat, not for the class")]
        pub diesel_power_max: Quantity<f64>,
        #[sysml::attr(unit = "W", tbd_value = "varies by model: the motor power is stated per boat, not for the class")]
        pub electric_motor_power: Quantity<f64>,
    }

    /// Type VIIA class (abstract variant; per-boat values redefined on the class).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiA {
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "A Type VIIA U-boat had an overall length of 64.51 m, a beam of 5.85 m and a draft of 4.37 m."
        #[sysml::attr(redefines = "length", unit = "m", default = 64.51)]
        pub length: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "A Type VIIA U-boat had an overall length of 64.51 m, a beam of 5.85 m and a draft of 4.37 m."
        #[sysml::attr(redefines = "beam", unit = "m", default = 5.85)]
        pub beam: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "A Type VIIA U-boat had an overall length of 64.51 m, a beam of 5.85 m and a draft of 4.37 m."
        #[sysml::attr(redefines = "draught", unit = "m", default = 4.37)]
        pub draught: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "On the surface a Type VIIA displaced 626 t, and submerged 745 t." (626 t = 626000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 626000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "On the surface a Type VIIA displaced 626 t, and submerged 745 t." (745 t = 745000 kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 745000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "which gave a maximum speed of 16 kn" (16 kn = 8.2311 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 8.2311)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "Maximum submerged speed was 8 kn" (8 kn = 4.1156 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.1156)]
        pub max_submerged_speed: Quantity<f64>,
    }

    /// Type VIIB class: four design requirements formulated (see REQ-VIIB-001).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[sysml::satisfy(req = TypeViiBTurningCircleReq, id = "REQ-VIIB-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {}

    /// Type VIIC class (sonar-space variant; the base for U-96).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {}

    /// Type VIIF class: torpedo-supply variant of the Type VIIC (extra compartment, 20 torpedoes).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiF {
        /// Source: Type VII submarine › Subclasses › Type VIIF (line 81): "The Type VIIF had the same engines as the Type VIIC, but at 1084 t was much heavier." (1084 t = 1084000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 1084000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIF (line 79): "The extra compartment measured 10.5 m and had an extra torpedo hatch to load 20 torpedoes, which were stored in four banks."
        #[sysml::attr(redefines = "torpedoLoad", dimensionless, default = 20.0)]
        pub torpedo_load: f64,
    }

    /// Type VIID class: SMA minelayer variant of the Type VIIC (added mineshaft section).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiD {
        /// Source: Type VII submarine › Subclasses › Type VIID (line 71): "the Type VIIC was developed into a Type VIID SMA minelayer by simply adding a 9.8 m section with five mineshafts"
        #[sysml::attr(unit = "m", default = 9.8)]
        pub extra_section_length: Quantity<f64>,
    }

    /// U-47, a Type VIIB built to the class blueprint.
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[sysml::satisfy(req = OperatingDepthReq, id = "REQ-DEP-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 13): "She had a total length of 66.50 m"
        #[sysml::attr(redefines = "length", unit = "m", default = 66.5)]
        pub length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "and a draught of 4.74 m"
        #[sysml::attr(redefines = "draught", unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "U-47 had a displacement of 753 t when at the surface" (753 t = 753000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "857 t while submerged" (857 t = 857000 kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a maximum surface speed of 17.9 kn" (17.9 kn = 9.2086 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.2086)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a maximum submerged speed of 8 kn" (8 kn = 4.1156 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.1156)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "U-47 was fitted with five 53.3 cm torpedo tubes (four fitted at the bow and one at the stern), fourteen torpedoes"
        #[sysml::attr(redefines = "torpedoLoad", dimensionless, default = 14.0)]
        pub torpedo_load: f64,
        /// Source: German submarine U-47 (1938) › Design (line 13): "The boat had a complement of between forty-four and sixty."
        #[sysml::attr(redefines = "complementMin", dimensionless, default = 44.0)]
        pub complement_min: f64,
        /// Source: German submarine U-47 (1938) › Design (line 13): "The boat had a complement of between forty-four and sixty."
        #[sysml::attr(redefines = "complementMax", dimensionless, default = 60.0)]
        pub complement_max: f64,
        /// Source: German submarine U-47 (1938) › Design (line 13): "when surfaced, she could travel 8700 nmi at 10 kn" (8700 nmi = 16112400 m)
        #[sysml::attr(redefines = "surfacedRange", unit = "m", default = 16112400.0)]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "the boat could operate for 90 nmi at 4 kn" (90 nmi = 166680 m)
        #[sysml::attr(redefines = "submergedRange", unit = "m", default = 166680.0)]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS for use while surfaced" (2800 PS = 2059396.5 W)
        #[sysml::attr(redefines = "dieselPowerMin", unit = "W", default = 2059396.5)]
        pub diesel_power_min: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS for use while surfaced" (3200 PS = 2353596.0 W)
        #[sysml::attr(redefines = "dieselPowerMax", unit = "W", default = 2353596.0)]
        pub diesel_power_max: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS for use while submerged" (750 PS = 551624.1 W)
        #[sysml::attr(redefines = "electricMotorPower", unit = "W", default = 551624.1)]
        pub electric_motor_power: Quantity<f64>,
    }

    /// U-96, a Type VIIC built to the class blueprint.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[sysml::satisfy(req = OperatingDepthReq, id = "REQ-DEP-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 11): "She had a total length of 67.10 m"
        #[sysml::attr(redefines = "length", unit = "m", default = 67.1)]
        pub length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "and a draught of 4.74 m"
        #[sysml::attr(redefines = "draught", unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "U-96 had a displacement of 769 t when at the surface" (769 t = 769000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "871 t while submerged" (871 t = 871000 kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "a maximum surface speed of 17.7 kn" (17.7 kn = 9.1057 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.1057)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "a maximum submerged speed of 7.6 kn" (7.6 kn = 3.9098 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.9098)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "U-96 was fitted with five 53.3 cm torpedo tubes (four fitted at the bow and one at the stern), fourteen torpedoes"
        #[sysml::attr(redefines = "torpedoLoad", dimensionless, default = 14.0)]
        pub torpedo_load: f64,
        /// Source: German submarine U-96 (1940) › Design (line 11): "The boat had a complement of between forty-four and sixty."
        #[sysml::attr(redefines = "complementMin", dimensionless, default = 44.0)]
        pub complement_min: f64,
        /// Source: German submarine U-96 (1940) › Design (line 11): "The boat had a complement of between forty-four and sixty."
        #[sysml::attr(redefines = "complementMax", dimensionless, default = 60.0)]
        pub complement_max: f64,
        /// Source: German submarine U-96 (1940) › Design (line 11): "she could travel 8500 nmi at 10 kn" (8500 nmi = 15742000 m)
        #[sysml::attr(redefines = "surfacedRange", unit = "m", default = 15742000.0)]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "the boat could operate for 80 nmi at 4 kn" (80 nmi = 148160 m)
        #[sysml::attr(redefines = "submergedRange", unit = "m", default = 148160.0)]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "producing a total of 2800 to 3200 PS for use while surfaced" (2800 PS = 2059396.5 W)
        #[sysml::attr(redefines = "dieselPowerMin", unit = "W", default = 2059396.5)]
        pub diesel_power_min: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "producing a total of 2800 to 3200 PS for use while surfaced" (3200 PS = 2353596.0 W)
        #[sysml::attr(redefines = "dieselPowerMax", unit = "W", default = 2353596.0)]
        pub diesel_power_max: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "two AEG GU 460/8–27 double-acting electric motors producing a total of 750 PS for use while submerged" (750 PS = 551624.1 W)
        #[sysml::attr(redefines = "electricMotorPower", unit = "W", default = 551624.1)]
        pub electric_motor_power: Quantity<f64>,
    }
}
/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Shaft power delivered by a diesel engine or electric motor to a propeller shaft.
    /// No class-level value: the power is stated per boat on each boat part.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPower {
        #[sysml::attr(unit = "W", tbd_value = "payload type: the power is a per-boat value, not a single class value")]
        pub power: Quantity<f64>,
    }

    /// Directed shaft-power output port (connect to `Conjugated<ShaftPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPowerPort {
        #[sysml::out_item]
        pub shaft: ShaftPower,
    }

    /// Typed interface carrying shaft power from an engine or motor to a propeller shaft.
    #[sysml::interface]
    pub struct ShaftPowerLink {
        #[sysml::end]
        pub source: ShaftPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ShaftPowerPort>,
    }
}
