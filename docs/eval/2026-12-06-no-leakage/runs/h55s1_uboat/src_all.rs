/// STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the product line.
#[sysml::package(name = "TypeViiUboatContext", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Type VII product-line context: the individual units modeled from the sources.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub type_vii_a: TypeViiA,
        #[sysml::part]
        pub type_vii_c41: TypeViiC41,
        #[sysml::part]
        pub type_vii_c42: TypeViiC42,
        #[sysml::part]
        pub type_vii_d: TypeViiD,
        #[sysml::part]
        pub type_vii_e: TypeViiE,
        #[sysml::part]
        pub type_vii_f: TypeViiF,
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

    /// Operating depth limit for the Type VII boat.
    #[sysml::requirement(id = "TVII-REQ-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 11): \"The boat was capable of operating at depths of up to 230 m.\"")]
    #[sysml::require_constraint(measured_operating_depth <= max_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthReq {
        /// Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }

    /// VIIB requirement: smaller turning circle.
    #[sysml::requirement(id = "TVII-REQ-002")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"")]
    #[sysml::tbd(reason = "the source names a smaller turning circle as a goal but gives no circle diameter", resolve_by = "preliminary")]
    #[sysml::require_constraint(measured_turning_circle <= max_turning_circle)]
    #[derive(Debug, Clone, Copy)]
    pub struct TurningCircleReq {
        #[sysml::attr(unit = "m", tbd_value = "the source names a smaller turning circle as a goal but gives no circle diameter")]
        pub max_turning_circle: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_turning_circle: Quantity<f64>,
    }

    /// VIIB requirement: better surface speed.
    #[sysml::requirement(id = "TVII-REQ-003")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"")]
    #[sysml::tbd(reason = "the source names better surface speed as a goal but gives no speed threshold", resolve_by = "preliminary")]
    #[sysml::require_constraint(measured_surface_speed >= min_surface_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SurfaceSpeedReq {
        #[sysml::attr(unit = "m/s", tbd_value = "the source names better surface speed as a goal but gives no speed threshold")]
        pub min_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_surface_speed: Quantity<f64>,
    }

    /// VIIB requirement: larger range.
    #[sysml::requirement(id = "TVII-REQ-004")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"")]
    #[sysml::tbd(reason = "the source names larger range as a goal but gives no range threshold", resolve_by = "preliminary")]
    #[sysml::require_constraint(measured_range >= min_range)]
    #[derive(Debug, Clone, Copy)]
    pub struct RangeReq {
        #[sysml::attr(unit = "m", tbd_value = "the source names larger range as a goal but gives no range threshold")]
        pub min_range: Quantity<f64>,
        #[sysml::attr(unit = "m", evidence)]
        pub measured_range: Quantity<f64>,
    }

    /// VIIB requirement: more torpedoes.
    #[sysml::requirement(id = "TVII-REQ-005")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"")]
    #[sysml::tbd(reason = "the source names more torpedoes as a goal but gives no torpedo count threshold", resolve_by = "preliminary")]
    #[sysml::require_constraint(measured_torpedoes >= min_torpedoes)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoCapacityReq {
        #[sysml::attr(dimensionless, tbd_value = "the source names more torpedoes as a goal but gives no torpedo count threshold")]
        pub min_torpedoes: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_torpedoes: Quantity<f64>,
    }
}
/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): Type VII component, variant and unit definitions.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Torpedo tube (four bow tubes and one stern tube on every Type VII).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        #[sysml::port]
        pub fire_in: Conjugated<TorpedoFirePort>,
    }

    /// Double-acting electric motor for submerged propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DoubleActingMotor {
        #[sysml::attr(unit = "W", tbd_value = "the source gives 750 PS for the two motors together, not per motor")]
        pub rated_power: Quantity<f64>,
        #[sysml::port]
        pub drive_out: ShaftPowerPort,
    }

    /// MAN M6V40/46 surface diesel (Type VIIA).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselM6V40 {
        #[sysml::attr(unit = "W", tbd_value = "the source gives 2300 bhp for the two engines together, not per engine")]
        pub rated_power: Quantity<f64>,
        #[sysml::port]
        pub drive_out: ShaftPowerPort,
    }

    /// Germaniawerft F46 supercharged surface diesel (Type VIIB and VIIC family).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselF46 {
        #[sysml::attr(unit = "W", tbd_value = "the source gives combined power for the two engines (PS or bhp), not per engine")]
        pub rated_power: Quantity<f64>,
        #[sysml::port]
        pub drive_out: ShaftPowerPort,
    }

    /// Shared Type VII boat definition: hull dimensions, depth, torpedo tubes and motors.
    #[sysml::part(abstract)]
    #[sysml::satisfy(req = OperatingDepthReq, id = "TVII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        #[sysml::attr(unit = "m", tbd_value = "varies by variant: each variant states its own overall length")]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant: each variant states its own beam")]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant: each variant states its own draught")]
        pub draught: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by variant: each variant states its own surface displacement")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by variant: each variant states its own submerged displacement")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "the sources state operating depth for the units U-47 and U-96 only, not for the class")]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::part(mult = "5")]
        pub torpedo_tube: [TorpedoTube; 5],
        #[sysml::part(mult = "2")]
        pub motor: [DoubleActingMotor; 2],
        #[sysml::attr(unit = "m/s", tbd_value = "varies by unit: each unit states its own maximum surface speed")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by unit: each unit states its own maximum submerged speed")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by unit: each unit states its own surfaced range")]
        pub surfaced_range: Quantity<f64>,
    }

    /// Type VIIA variant.
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiA {
        /// Source: Type VII submarine › Subclasses › Type VIIA (line 29): "A Type VIIA U-boat had an overall length of 64.51 m, a beam of 5.85 m and a draft of 4.37 m."
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 64.51)]
        pub overall_length: Quantity<f64>,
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
        #[sysml::part(mult = "2")]
        pub diesel: [DieselM6V40; 2],
    }

    /// Type VIIB variant.
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[sysml::satisfy(req = TurningCircleReq, id = "TVII-REQ-002")]
    #[sysml::satisfy(req = SurfaceSpeedReq, id = "TVII-REQ-003")]
    #[sysml::satisfy(req = RangeReq, id = "TVII-REQ-004")]
    #[sysml::satisfy(req = TorpedoCapacityReq, id = "TVII-REQ-005")]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        #[sysml::attr(redefines = "overallLength", unit = "m", tbd_value = "the source gives only a 2 m hull extension over Type VIIA, not an absolute length")]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", tbd_value = "the source gives only a 120 t increase in surface displacement over Type VIIA, not an absolute value")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::part(mult = "2")]
        pub diesel: [DieselF46; 2],
    }

    /// Type VIIC variant (sonar-capable frame section).
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        #[sysml::attr(redefines = "overallLength", unit = "m", tbd_value = "the sources give Type VIIC length only per unit, not for the class")]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", tbd_value = "the sources give Type VIIC surface displacement only per unit, not for the class")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::part(mult = "2")]
        pub diesel: [DieselF46; 2],
    }

    /// Type VIIC/41: strengthened pressure hull for greater diving depth.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC41 {
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", tbd_value = "the source gives only a 20% diving-depth increase over Type VIIC, not an absolute depth")]
        pub max_operating_depth: Quantity<f64>,
    }

    /// Type VIIC/42: thicker pressure hull, wider beam, lengthened hull.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC42 {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/42 (line 61): "needing an increase from 4.7 m to 5 m in beam"
        #[sysml::attr(redefines = "beam", unit = "m", default = 5.0)]
        pub beam: Quantity<f64>,
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", tbd_value = "the source gives hull weight (68.3 t to 154.3 t), not surface displacement")]
        pub surface_displacement: Quantity<f64>,
    }

    /// Type VIID: SMA minelayer, a 9.8 m section with five mineshafts added to the Type VIIC.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiD {
        #[sysml::attr(redefines = "overallLength", unit = "m", tbd_value = "the source gives only a 9.8 m section added to the Type VIIC, not a total length")]
        pub overall_length: Quantity<f64>,
    }

    /// Type VIIE: design-only project to try lightweight Deutz V12 two-stroke diesels in a Type VIIC; never built.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiE {}

    /// Type VIIF: torpedo supply boat, an extra compartment added to the Type VIIC.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiF {
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", tbd_value = "the source gives a 1084 t weight without saying surface or submerged")]
        pub surface_displacement: Quantity<f64>,
    }

    /// U-47, built as a Type VIIB.
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "She had a total length of 66.50 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 66.50)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.20)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a draught of 4.74 m"
        #[sysml::attr(redefines = "draught", unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface and 857 t while submerged." (753 t = 753000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface and 857 t while submerged." (857 t = 857000 kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum surface speed of 17.9 kn" (17.9 kn = 9.2086 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.2086)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (8 kn = 4.1156 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.1156)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "when surfaced, she could travel 8700 nmi at 10 kn" (8700 nmi = 16112400 m)
        #[sysml::attr(redefines = "surfacedRange", unit = "m", default = 16112400.0)]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
    }

    /// U-96, built as a Type VIIC.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 67.10)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.20)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a draught of 4.74 m"
        #[sysml::attr(redefines = "draught", unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface and 871 t while submerged." (769 t = 769000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface and 871 t while submerged." (871 t = 871000 kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum surface speed of 17.7 kn" (17.7 kn = 9.1057 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.1057)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (7.6 kn = 3.9098 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.9098)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "when surfaced, she could travel 8500 nmi at 10 kn" (8500 nmi = 15742000 m)
        #[sysml::attr(redefines = "surfacedRange", unit = "m", default = 15742000.0)]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
    }
}
/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Shaft (propulsion) power delivered by a drive unit to a propeller shaft.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPower {
        #[sysml::attr(unit = "W", tbd_value = "interface payload: the sources state power per drive unit pair, not per shaft")]
        pub power: Quantity<f64>,
    }

    /// Torpedo firing command sent to one torpedo tube.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoFireCommand {
        #[sysml::attr(dimensionless, tbd_value = "interface payload: the sources do not state a firing-command format")]
        pub tube_index: Quantity<f64>,
    }

    /// Directed shaft-power output port (connect to `Conjugated<ShaftPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ShaftPowerPort {
        #[sysml::out_item]
        pub power: ShaftPower,
    }

    /// Directed torpedo fire output port (connect to `Conjugated<TorpedoFirePort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoFirePort {
        #[sysml::out_item]
        pub fire: TorpedoFireCommand,
    }

    /// Abstract parent of the Type VII interfaces.
    #[sysml::interface(abstract)]
    pub struct TypeViiUboatChannel {}

    /// Typed interface carrying shaft power.
    #[sysml::interface]
    #[sysml::specializes(TypeViiUboatChannel)]
    pub struct DriveShaftLink {
        #[sysml::end]
        pub source: ShaftPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ShaftPowerPort>,
    }

    /// Typed interface carrying torpedo fire commands.
    #[sysml::interface]
    #[sysml::specializes(TypeViiUboatChannel)]
    pub struct TorpedoFireLink {
        #[sysml::end]
        pub source: TorpedoFirePort,
        #[sysml::end]
        pub sink: Conjugated<TorpedoFirePort>,
    }
}
