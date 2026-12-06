//! `TypeViiUboat` system model (German Type VII U-boat, focus Type VIIC; Type VIIB distinctions
//! noted in docs), built from the `type_vii` docmem KB.
//!
//! Layers: 1 Types, 2 Requirements, 3 Subsystems, 4 Context (single top-level part).
//! Values not stated in the source are `tbd_value` (never invented numbers).
//! Non-SI units are converted to SI with the original unit noted in `///` docs.

use sysml_dsl::prelude::*;

/// Layer 1 (`TypeViiUboatTypes`): interface items, ports and the electrical link.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power exchanged between battery and electric motor (interface signal item).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        /// Source: interface signal modeling convention (no KB value; not a specification).
        #[sysml::attr(default = 0.0, unit = "W")]
        pub power: Quantity<f64>,
    }

    /// Directed electrical output port (connect to `Conjugated<ElectricalOutPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalOutPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Typed interface carrying electrical power from battery to motor.
    #[sysml::interface]
    pub struct ElectricalLink {
        #[sysml::end]
        pub source: ElectricalOutPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricalOutPort>,
    }
}

/// Layer 2 (`TypeViiUboatRequirements`): requirements stated in the KB, with provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Snorkel raised-speed limit.
    #[sysml::requirement(id = "VII-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.\"")]
    #[sysml::require_constraint(measured_raised_speed <= max_raised_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedRequirement {
        /// Source: Submarine snorkel › Operational limitations (line 25): "limited to six knots" (6 kn converted to 3.0867 m/s).
        #[sysml::attr(default = 3.0867, unit = "m/s")]
        pub max_raised_speed: Quantity<f64>,
        /// EVIDENCE: measured speed with snorkel raised (no default; a test supplies it).
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_raised_speed: Quantity<f64>,
    }

    /// Diving depth requirement (absolute value not given in the KB).
    #[sysml::requirement(id = "VII-REQ-002")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): \"By increasing the thickness of the hull from 18.5 mm to 21 mm mm, diving depth increased by 20%.\"")]
    #[sysml::require_constraint(required_diving_depth <= measured_diving_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingDepthRequirement {
        /// TBD: the KB gives only a relative +20% for VIIC/41 and no absolute diving depth.
        #[sysml::attr(unit = "m", tbd_value = "absolute diving depth not stated in KB (only +20% relative to base Type VIIC)")]
        pub required_diving_depth: Quantity<f64>,
        /// EVIDENCE: measured diving depth (no default; a test supplies it).
        #[sysml::attr(unit = "m", evidence)]
        pub measured_diving_depth: Quantity<f64>,
    }
}

/// Layer 3 (`TypeViiUboatSubsystems`): reusable part definitions (the "boxes").
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Type VII submarine › Design
    /// Single-hull design: the outer hull is also the pressure hull.
    #[sysml::part]
    #[sysml::satisfy(req = DivingDepthRequirement, id = "VII-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "increasing the thickness of the hull from 18.5 mm to 21 mm" (base Type VIIC 18.5 mm).
        #[sysml::attr(default = 0.0185, unit = "m")]
        pub hull_thickness: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIC (line 47)
    /// Diesel engine for surface propulsion and battery charging.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "equipped with the 2800 bhp MAN M6V40/46" (2800 bhp at 745.7 W/bhp; the 3200 bhp Germaniawerft F46 is the alternative).
        #[sysml::attr(default = 2.088e6, unit = "W")]
        pub rated_power: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Design (line 11)
    /// Electric motor driven by the batteries when submerged.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        /// TBD: the KB gives no rating for the Type VIIC electric motors.
        #[sysml::attr(unit = "W", tbd_value = "Type VIIC electric motor rating not stated in KB")]
        pub rated_power: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<ElectricalOutPort>,
    }

    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout (line 123)
    /// Battery banks below the crew quarters, feeding the electric motors.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        /// TBD: the KB describes battery compartments but gives no capacity.
        #[sysml::attr(unit = "J", tbd_value = "battery capacity not stated in KB")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub power_out: ElectricalOutPort,
    }

    /// Provenance: Submarine snorkel › Operational limitations (line 25)
    /// Air-intake and exhaust mast allowing diesel running while submerged.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedRequirement, id = "VII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {}

    /// Provenance: Type VII submarine › Armament (line 17)
    /// Torpedo tubes and stowage: four bow and one stern 53.3 cm tubes.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoArmament {
        /// Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes" (bow tubes).
        #[sysml::attr(default = 4.0, dimensionless)]
        pub bow_tube_count: f64,
        /// Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes" (stern tube).
        #[sysml::attr(default = 1.0, dimensionless)]
        pub stern_tube_count: f64,
        /// Source: Type VII submarine › Armament (line 17): "Five torpedoes were carried in the tubes".
        #[sysml::attr(default = 5.0, dimensionless)]
        pub internal_torpedo_count: f64,
        /// Source: Type VII submarine › Armament (line 17): "Two extra spare torpedoes were carried externally in a watertight container".
        #[sysml::attr(default = 2.0, dimensionless)]
        pub external_spare_count: f64,
        /// Source: Type VII submarine › Armament (line 17): "53.3 cm torpedo tubes" (53.3 cm converted to 0.533 m).
        #[sysml::attr(default = 0.533, unit = "m")]
        pub tube_caliber: Quantity<f64>,
        #[sysml::part]
        pub torpedo_g7a: TorpedoG7a,
        #[sysml::part]
        pub torpedo_g7e: TorpedoG7e,
    }

    /// Provenance: G7a torpedo (line 3)
    /// Shared torpedo attributes. Defaults hold the G7a(TI) values; the G7e specializes and redefines them.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct Torpedo {
        /// Source: G7a torpedo (line 3): "533.4 mm in diameter" (533.4 mm converted to 0.5334 m).
        #[sysml::attr(default = 0.5334, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm" (7163 mm converted to 7.163 m).
        #[sysml::attr(default = 7.163, unit = "m")]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Speed: 30 kn / 40 kn / 44 kn" (40 kn "Nahschuss" converted to 20.5778 m/s).
        #[sysml::attr(default = 20.5778, unit = "m/s")]
        pub max_speed: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Max running distance: 12000 m (30 kn) / 7500 m (40 kn) / 5000 m (44 kn)" (40 kn case).
        #[sysml::attr(default = 7500.0, unit = "m")]
        pub range_at_max_speed: Quantity<f64>,
    }

    /// Provenance: G7a torpedo (line 3)
    /// Steam (wet-heater) standard torpedo, straight-running, unguided; "TI" = first torpedo.
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7a {
        /// Source: G7a torpedo (line 3): "Weight (prepared for launch with warhead): 1538 kg".
        #[sysml::attr(default = 1538.0, unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: G7e torpedo (line 3)
    /// Electric torpedo used for day attacks; the G7e(TIII) / TIIIa figures are used here.
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7e {
        /// Source: G7e torpedo (line 3): "about 7.2 m in length".
        #[sysml::attr(redefines = "length", default = 7.2, unit = "m")]
        pub length: Quantity<f64>,
        /// Source: G7e torpedo (line 3): "All were powered by 60-72 kW electric motors" (lower bound).
        #[sysml::attr(default = 60000.0, unit = "W")]
        pub motor_power_min: Quantity<f64>,
        /// Source: G7e torpedo (line 3): "All were powered by 60-72 kW electric motors" (upper bound).
        #[sysml::attr(default = 72000.0, unit = "W")]
        pub motor_power_max: Quantity<f64>,
        /// Source: G7e torpedo (line 3), TIIIa paragraph: "The TIIIa had a range of 7500 m and could achieve 30 kn" (30 kn converted to 15.4333 m/s).
        #[sysml::attr(redefines = "maxSpeed", default = 15.4333, unit = "m/s")]
        pub max_speed: Quantity<f64>,
    }

    /// Provenance: 8.8 cm SK C/35 naval gun (line 3)
    /// Quick-firing deck gun forward of the conning tower (removed from late 1942 per Type VII armament history).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: 8.8 cm SK C/35 naval gun (line 3): "fired a 9.5 kg projectile 88 mm in diameter" (88 mm converted to 0.088 m).
        #[sysml::attr(default = 0.088, unit = "m")]
        pub caliber: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun (line 3): "weighed 776 kg".
        #[sysml::attr(default = 776.0, unit = "kg")]
        pub mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun (line 3): "had an overall length of 3.985 m".
        #[sysml::attr(default = 3.985, unit = "m")]
        pub overall_length: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun (line 3): "A 2.82 kg propellent charge produced muzzle velocity of 700 m/s".
        #[sysml::attr(default = 700.0, unit = "m/s")]
        pub muzzle_velocity: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › History › Naval guns (line 25): "nominal ammunition allowance of 220 rounds".
        #[sysml::attr(default = 220.0, dimensionless)]
        pub ammunition_count: f64,
    }

    /// Provenance: Type VII submarine › Design (line 11)
    /// Shared Type VII boat architecture (abstract; concrete class specializes it).
    #[sysml::part(abstract)]
    #[sysml::connect(
        interface = ElectricalLink,
        name = "batteryToMotor",
        from = battery.power_out,
        to = electric_motor.power_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        /// Source: Type VII submarine › Design (line 11): "resulted in a very short diving time of 30 seconds".
        #[sysml::attr(default = 30.0, unit = "s")]
        pub diving_time: Quantity<f64>,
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
        pub torpedo_armament: TorpedoArmament,
        #[sysml::part]
        pub deck_gun: DeckGun,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIC (line 47)
    /// Type VIIC: the focus class; top speed 17 kn (converted to 8.7456 m/s).
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiCBoat {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "which gave a top speed of 17 kn".
        #[sysml::attr(default = 8.7456, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
    }
}

/// Layer 4 (`TypeViiUboatContext`): the single top-level context.
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Provenance: Type VII submarine › Subclasses › Type VIIC (line 47)
    /// Top-level system context: one Type VIIC boat.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub boat: TypeViiCBoat,
    }
}

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules (in layer
/// order) into one `sysml_ir::Model`.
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
    fn requirements_are_emitted_and_satisfied() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("SnorkelSpeedRequirement"));
        assert!(sysml.contains("DivingDepthRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn unstated_values_are_tbds_not_numbers() {
        // Diving depth limit, motor rating and battery capacity are not in the KB.
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(tbds.len() >= 3, "{tbds:#?}");
    }
}
