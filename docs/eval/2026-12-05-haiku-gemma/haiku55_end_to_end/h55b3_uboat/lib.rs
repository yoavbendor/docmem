//! `TypeViiUboat` system model (German Type VII U-boat), built from the `type_vii` KB scope.
//!
//! Layered structure:
//! 1. `TypeViiUboatTypes`        - payload items, ports (the "arrows").
//! 2. `TypeViiUboatRequirements` - requirements with document provenance.
//! 3. `TypeViiUboatSubsystems`   - reusable Type VII hardware, class parts (VIIB / VIIC) and boat instances (U-47, U-96).
//! 4. `TypeViiUboatContext`      - ONE top-level context part composing the boat instances.
//!
//! Units: SI only. Knots are converted to m/s (1 kn = 0.514444 m/s), metric tons to kg,
//! and metric horsepower (PS) to W (1 PS = 735.5 W). Original values are in the `///` notes.
//! Gaps in the source are TBDs (`tbd_value`), never invented values.

use sysml_dsl::prelude::*;

/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads and ports shared by the Type VII hardware.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power flow item (battery to electric motor).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerFlow {
        /// Electrical power transfer is implied by the battery-driven submerged propulsion but the KB gives no verified value.
        #[sysml::attr(unit = "W", tbd_value = "electrical power flow not quantified in the KB")]
        pub power: Quantity<f64>,
    }

    /// Electrical power output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub flow: ElectricPowerFlow,
    }
}

/// STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements stated in the KB, with provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Snorkel-raised speed limit: U-boats with snorkels raised were limited to six knots (= 3.0867 m/s).
    #[sysml::requirement(id = "TYPE-VII-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.\"")]
    #[sysml::require_constraint(measured_snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedRequirement {
        /// Source: Submarine snorkel › Operational limitations (line 25): "limited to six knots" (6 kn converted to m/s)
        #[sysml::attr(unit = "m/s", default = 3.0867)]
        pub max_snorkel_speed: Quantity<f64>,
        /// EVIDENCE: measured by a test / trial; no default.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_snorkel_speed: Quantity<f64>,
    }

    /// Operating depth: U-boats capable of operating at depths of up to 230 m.
    #[sysml::requirement(id = "TYPE-VII-REQ-002")]
    #[sysml::rationale("Source: German submarine U-96 (1940) › Design (line 9): \"capable of operating at depths of up to 230 m\"")]
    #[sysml::require_constraint(measured_operating_depth >= required_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthRequirement {
        /// Source: German submarine U-96 (1940) › Design (line 9): "capable of operating at depths of up to 230 m"
        #[sysml::attr(unit = "m", default = 230.0)]
        pub required_operating_depth: Quantity<f64>,
        /// EVIDENCE: measured by a test / trial; no default.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }

    /// Torpedo armament: all Type VII U-boats carried five bow and stern torpedo tubes.
    #[sysml::requirement(id = "TYPE-VII-REQ-003")]
    #[sysml::rationale("Source: Type VII submarine › Armament (line 17): \"All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes.\"")]
    #[sysml::require_constraint(measured_torpedo_tube_count >= required_torpedo_tube_count)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTubeCountRequirement {
        /// Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes" (count 5)
        #[sysml::attr(default = 5.0, dimensionless)]
        pub required_torpedo_tube_count: f64,
        /// EVIDENCE: counted on the as-built boat; no default.
        #[sysml::attr(dimensionless, evidence)]
        pub measured_torpedo_tube_count: f64,
    }
}

/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): Type VII hardware, class parts and boat instances.
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Pressure hull. Provenance: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "By increasing the thickness of the hull from 18.5 mm to 21 mm" (21 mm, VIIC/41 value)
        #[sysml::attr(unit = "m", default = 0.021)]
        pub hull_thickness: Quantity<f64>,
    }

    /// Diesel engines for surfaced propulsion. Provenance: German submarine U-96 (1940) › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        /// Source: German submarine U-96 (1940) › Design (line 9): "two Germaniawerft F46 four-stroke, six-cylinder supercharged diesel engines"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub diesel_engine_count: f64,
    }

    /// Electric motors for submerged propulsion. Provenance: German submarine U-47 (1938) › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        /// Source: German submarine U-47 (1938) › Design (line 11): "two AEG GU 460/8-276 double-acting electric motors"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub electric_motor_count: f64,
        #[sysml::port]
        pub power_in: Conjugated<ElectricPowerPort>,
    }

    /// Battery for submerged propulsion. The KB has no verified Type VII battery specification.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        #[sysml::attr(unit = "J", tbd_value = "Type VII battery capacity not in any verified KB passage")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub power_out: ElectricPowerPort,
    }

    /// Snorkel (air intake for the diesel engines while submerged). Realizes the snorkel speed limit.
    /// Provenance: Submarine snorkel › Operational limitations
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedRequirement, id = "TYPE-VII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {}

    /// Torpedo tube. Provenance: Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes" (53.3 cm = 0.533 m)
        #[sysml::attr(unit = "m", default = 0.533)]
        pub tube_diameter: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 deck gun. Provenance: 8.8 cm SK C/35 naval gun › Description
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub gun_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "had an overall length of 3.985 m"
        #[sysml::attr(unit = "m", default = 3.985)]
        pub gun_length: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The gun fired a 9.5 kg projectile 88 mm in diameter"
        #[sysml::attr(unit = "kg", default = 9.5)]
        pub projectile_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The gun fired a 9.5 kg projectile 88 mm in diameter" (88 mm = 0.088 m)
        #[sysml::attr(unit = "m", default = 0.088)]
        pub projectile_diameter: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "A 2.82 kg propellent charge produced muzzle velocity of 700 m/s"
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "the barrel is sometimes described as 45 caliber"
        #[sysml::attr(default = 45.0, dimensionless)]
        pub barrel_caliber_count: f64,
    }

    /// G7a(TI) standard straight-running torpedo. Provenance: G7a torpedo › Technical data for G7a(TI) torpedo
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7a {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "Diameter: 533.4 mm (21\")"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub weight: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "250–300 kg of various explosives depending on type of head" (lower bound)
        #[sysml::attr(unit = "kg", default = 250.0)]
        pub warhead_charge: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "Speed: 30 kn (\"Weitschuß\", WS)" (30 kn = 15.4333 m/s)
        #[sysml::attr(unit = "m/s", default = 15.4333)]
        pub speed_ws: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "40 kn (\"Nahschuß\", NS)" (40 kn = 20.5778 m/s)
        #[sysml::attr(unit = "m/s", default = 20.5778)]
        pub speed_ns: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "44 kn (\"Schnellschuß\", SS)" (44 kn = 22.6355 m/s)
        #[sysml::attr(unit = "m/s", default = 22.6355)]
        pub speed_ss: Quantity<f64>,
    }

    /// G7e torpedo, G7es (TIV) Falke variant. Provenance: G7e torpedo › G7es(TIV) Falke
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7e {
        /// Source: G7e torpedo › G7es(TIV) Falke (line 29): "it ran at 20 kn for 7500 m" (20 kn = 10.2889 m/s)
        #[sysml::attr(unit = "m/s", default = 10.2889)]
        pub run_speed: Quantity<f64>,
        /// Source: G7e torpedo › G7es(TIV) Falke (line 29): "it ran at 20 kn for 7500 m"
        #[sysml::attr(unit = "m", default = 7500.0)]
        pub run_distance: Quantity<f64>,
    }

    /// Shared Type VII hardware and attributes. Class and boat parts specialize this.
    /// Provenance: Type VII submarine › Armament; German submarine U-96 (1940) › Design
    #[sysml::part(abstract)]
    #[sysml::satisfy(req = TorpedoTubeCountRequirement, id = "TYPE-VII-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiSubmarine {
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part]
        pub diesel_engine: DieselEngine,
        #[sysml::part]
        pub electric_motor: ElectricMotor,
        #[sysml::part]
        pub battery: Battery,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub torpedo_tube: TorpedoTube,
        #[sysml::part]
        pub deck_gun: DeckGun,
        #[sysml::part]
        pub torpedo_g7a: TorpedoG7a,
        #[sysml::part]
        pub torpedo_g7e: TorpedoG7e,
        /// Source: German submarine U-96 (1940) › Design (line 9): "producing a total of 2800 to 3200 PS for use while surfaced" (lower bound; 2800 PS = 2.0594e6 W)
        #[sysml::attr(unit = "W", default = 2.0594e6)]
        pub surfaced_power: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "producing a total of 750 PS for use while submerged" (750 PS = 5.5162e5 W)
        #[sysml::attr(unit = "W", default = 5.5162e5)]
        pub submerged_power: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had two shafts and two 1.23 m propellers"
        #[sysml::attr(unit = "m", default = 1.23)]
        pub propeller_diameter: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had two shafts and two 1.23 m propellers"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub shaft_count: f64,
        /// Source: Type VII submarine › Armament (line 17): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes."
        #[sysml::attr(default = 5.0, dimensionless)]
        pub torpedo_tube_count: f64,
        /// Max operating depth for the Type VII class is not given in the KB (the Wikipedia spec table was lost); boat values are on the boat parts.
        #[sysml::attr(unit = "m", tbd_value = "Type VII class max operating depth not in any verified KB passage")]
        pub max_operating_depth: Quantity<f64>,
    }

    /// Type VIIB class. Provenance: Type VII submarine › Subclasses › Type VIIB
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiSubmarine)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBSubmarine {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "installing one rudder in line with each of the two propellers"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub rudder_count: f64,
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 43): "the hull was extended by 2 m to increase the internal fuel storage"
        #[sysml::attr(unit = "m", default = 2.0)]
        pub hull_extension: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "One spare torpedo for the stern tube was carried internally"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub internal_spare_torpedo_count: f64,
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "two more spare torpedoes ... were stored externally in pressure-tight containers"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub external_spare_torpedo_count: f64,
    }

    /// Type VIIC class. Provenance: Type VII submarine › Subclasses › Type VIIC
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiSubmarine)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiCSubmarine {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "The bow was extended by 13 cm in order to improve seaworthiness."
        #[sysml::attr(unit = "m", default = 0.13)]
        pub bow_extension: Quantity<f64>,
    }

    /// U-47: Type VIIB boat, commissioned 17 December 1938, instance of the Type VIIB class.
    /// Provenance: German submarine U-47 (1938) › Design
    #[sysml::part]
    #[sysml::specializes(TypeViiBSubmarine)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47Boat {
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface" (753 t = 753000 kg)
        #[sysml::attr(unit = "kg", default = 753000.0)]
        pub displacement_surface: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "857 t while submerged" (857 t = 857000 kg)
        #[sysml::attr(unit = "kg", default = 857000.0)]
        pub displacement_submerged: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "She had a total length of 66.50 m"
        #[sysml::attr(unit = "m", default = 66.5)]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a pressure hull length of 48.80 m"
        #[sysml::attr(unit = "m", default = 48.8)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a height of 9.50 m"
        #[sysml::attr(unit = "m", default = 9.5)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a draught of 4.74 m"
        #[sysml::attr(unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "maximum surface speed of 17.9 kn" (17.9 kn = 9.2086 m/s)
        #[sysml::attr(unit = "m/s", default = 9.2086)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (8 kn = 4.1156 m/s)
        #[sysml::attr(unit = "m/s", default = 4.1156)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "fourteen torpedoes"
        #[sysml::attr(default = 14.0, dimensionless)]
        pub torpedoes_carried_count: f64,
        /// Source: German submarine U-47 (1938) › Design (line 11): "capable of operating at depths of up to 230 m"
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
    }

    /// U-96: Type VIIC boat, instance of the Type VIIC class. Provenance: German submarine U-96 (1940) › Design
    #[sysml::part]
    #[sysml::specializes(TypeViiCSubmarine)]
    #[sysml::satisfy(req = OperatingDepthRequirement, id = "TYPE-VII-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct U96Boat {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface" (769 t = 769000 kg)
        #[sysml::attr(unit = "kg", default = 769000.0)]
        pub displacement_surface: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged" (871 t = 871000 kg)
        #[sysml::attr(unit = "kg", default = 871000.0)]
        pub displacement_submerged: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m"
        #[sysml::attr(unit = "m", default = 67.1)]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m"
        #[sysml::attr(unit = "m", default = 50.5)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a beam of 6.20 m, a height of 9.60 m"
        #[sysml::attr(unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a height of 9.60 m"
        #[sysml::attr(unit = "m", default = 9.6)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "and a draught of 4.74 m"
        #[sysml::attr(unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "maximum surface speed of 17.7 kn" (17.7 kn = 9.1057 m/s)
        #[sysml::attr(unit = "m/s", default = 9.1057)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "capable of operating at depths of up to 230 m"
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
    }
}

/// STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boat instances.
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level system context: the two verified Type VII boat instances.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub u47: U47Boat,
        #[sysml::part]
        pub u96: U96Boat,
    }
}

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules (in layer
/// order) into one `sysml_ir::Model`. Emit with `--omit-std` to keep the library packages out of the `.sysml` file.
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
    fn requirements_are_satisfied_and_gaps_are_tbds() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("satisfy requirement"));
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "expected the battery / class depth gaps to be TBDs");
    }
}
