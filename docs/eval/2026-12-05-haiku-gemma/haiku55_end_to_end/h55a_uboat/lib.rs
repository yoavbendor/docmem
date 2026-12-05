//! `TypeViiUboat` system model (Type VIIC focus, Type VIIB as a variant), built from the `type_vii` KB.
//!
//! Layered structure:
//! 1. `TypeViiUboatTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `TypeViiUboatRequirements` - requirements with document provenance.
//! 3. `TypeViiUboatSubsystems`   - reusable part definitions (the "boxes").
//! 4. `TypeViiUboatContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! Source gaps: the KB lost the Wikipedia Type VII specification table, so the Type VIIC
//! diesel power, electric motor power, battery capacity and absolute diving depth are TBD.
//! Non-SI source values are converted to SI and noted in `///` comments (kn -> m/s,
//! bhp -> W, nmi -> m, t -> kg, mm -> m).

use sysml_dsl::prelude::*;

/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power delivered from the battery bank to the electric motors (submerged propulsion).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        #[sysml::attr(default = 0.0, unit = "W")]
        pub power: Quantity<f64>,
    }

    /// Air drawn in through the snorkel head valve to supply the diesel engines while submerged.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct IntakeAir {
        #[sysml::attr(unit = "Pa", tbd_value = "intake air pressure not stated in the KB")]
        pub pressure: Quantity<f64>,
    }

    /// Electrical power output port (connect to `Conjugated<ElectricalPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPowerPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Intake air output port (connect to `Conjugated<IntakeAirPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct IntakeAirPort {
        #[sysml::out_item]
        pub air: IntakeAir,
    }

    /// Typed interface carrying electrical power from battery to motors.
    #[sysml::interface]
    pub struct ElectricalPowerLink {
        #[sysml::end]
        pub source: ElectricalPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricalPowerPort>,
    }

    /// Typed interface carrying intake air from the snorkel to the diesel engines.
    #[sysml::interface]
    pub struct IntakeAirLink {
        #[sysml::end]
        pub source: IntakeAirPort,
        #[sysml::end]
        pub sink: Conjugated<IntakeAirPort>,
    }
}

/// STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Snorkel raised-speed limit: with snorkels raised, U-boats were limited to six knots
    /// (6 kn = 3.0867 m/s, converted to SI) to avoid damaging or breaking the snorkel tube.
    #[sysml::requirement(id = "VII-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations: 'U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.'")]
    #[sysml::require_constraint(measured_raised_speed <= max_raised_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelRaisedSpeedRequirement {
        /// LIMIT: six knots (6 kn = 3.0867 m/s).
        #[sysml::attr(unit = "m/s", default = 3.0867)]
        pub max_raised_speed: Quantity<f64>,
        /// EVIDENCE: measured by a test case; no default.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_raised_speed: Quantity<f64>,
    }

    /// Pressure hull diving depth: the Type VII pressure hull shall reach a diving depth of at least
    /// the design value. The KB gives only relative gains (Type VIIC/41 +20% from thicker hull), no absolute depth.
    #[sysml::requirement(id = "VII-REQ-002")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41: thicker hull (18.5 mm to 21 mm) increased diving depth by 20%. No absolute diving depth stated in the KB.")]
    #[sysml::tbd(
        reason = "absolute diving depth not stated in the KB (Wikipedia spec table lost)",
        resolve_by = "preliminary"
    )]
    #[sysml::require_constraint(measured_diving_depth >= min_diving_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingDepthRequirement {
        /// LIMIT: not in any verified source, so no number.
        #[sysml::attr(unit = "m", tbd_value = "absolute diving depth not stated in the KB")]
        pub min_diving_depth: Quantity<f64>,
        /// EVIDENCE: no default; a test / verification case supplies it.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_diving_depth: Quantity<f64>,
    }
}

/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`).
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Type VIIC pressure hull. Single-hull boat: the outer hull is also the pressure hull.
    /// Provenance: Type VII submarine › Design; Type VII submarine › Subclasses › Type VIIC › Type VIIC/41
    #[sysml::part]
    #[sysml::satisfy(req = DivingDepthRequirement, id = "VII-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Type VIIC base hull thickness, 18.5 mm (0.0185 m).
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub hull_thickness: Quantity<f64>,
        /// Very short diving time of 30 seconds, due to the diving tanks in the bow and stern.
        #[sysml::attr(unit = "s", default = 30.0)]
        pub diving_time: Quantity<f64>,
        /// Absolute diving depth: not stated in the KB.
        #[sysml::attr(unit = "m", tbd_value = "absolute diving depth not stated in the KB")]
        pub diving_depth: Quantity<f64>,
    }

    /// Type VIIC/41 pressure hull variant: hull thickness raised from 18.5 mm to 21 mm (0.021 m),
    /// increasing diving depth by 20% over the Type VIIC.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHullVIIC41 {
        #[sysml::attr(unit = "m", default = 0.021)]
        pub hull_thickness: Quantity<f64>,
    }

    /// Type VIIB variant: hull extended by 2 m, saddle tanks with 40 t fuel adding 2500 nmi
    /// range at 10 kn (2500 nmi = 4 630 000 m), standard displacement 517 t (517 000 kg),
    /// diesel options MAN M6V40/46 at 2800 bhp (2.088 MW) and Germaniawerft F46 at 3200 bhp (2.386 MW).
    /// Provenance: Type VII submarine › Subclasses › Type VIIB
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeVIIBVariant {
        #[sysml::attr(unit = "m", default = 2.0)]
        pub hull_extension: Quantity<f64>,
        #[sysml::attr(unit = "kg", default = 40000.0)]
        pub saddle_tank_fuel: Quantity<f64>,
        #[sysml::attr(unit = "m", default = 4630000.0)]
        pub saddle_tank_range_gain: Quantity<f64>,
        #[sysml::attr(unit = "kg", default = 517000.0)]
        pub standard_displacement: Quantity<f64>,
        #[sysml::attr(unit = "W", default = 2087960.0)]
        pub man_diesel_power: Quantity<f64>,
        #[sysml::attr(unit = "W", default = 2386240.0)]
        pub germaniawerft_diesel_power: Quantity<f64>,
    }

    /// Snorkel: allows the diesel engines to run while submerged, drawing air from above the surface.
    /// Raised snorkel limited to six knots. Exhaust visible up to about 4.5 km on the surface.
    /// Provenance: Submarine snorkel › Operational limitations; Submarine snorkel › History
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelRaisedSpeedRequirement, id = "VII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: IntakeAirPort,
        #[sysml::attr(unit = "m/s", default = 3.0867)]
        pub max_raised_speed: Quantity<f64>,
        /// Surface visibility of diesel exhaust: about 4.5 km (4500 m).
        #[sysml::attr(unit = "m", default = 4500.0)]
        pub exhaust_visibility_range: Quantity<f64>,
    }

    /// Diesel propulsion for surface running (and submerged running via snorkel).
    /// Type VIIC maximum speed 17 kn (8.7455 m/s). Rated power for the VIIC is not stated in the KB.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC › Type VIIC/42; Type VII submarine › Subclasses › Type VIIB
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselPropulsion {
        #[sysml::port]
        pub air_in: Conjugated<IntakeAirPort>,
        #[sysml::attr(unit = "W", tbd_value = "Type VIIC diesel rated power not stated in the KB")]
        pub rated_power: Quantity<f64>,
        #[sysml::attr(unit = "m/s", default = 8.7455)]
        pub max_surface_speed: Quantity<f64>,
    }

    /// Battery bank supplying the electric motors for submerged propulsion.
    /// Capacity is not stated in the KB.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC (battery data not in verified passages)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryBank {
        #[sysml::port]
        pub power_out: ElectricalPowerPort,
        #[sysml::attr(unit = "J", tbd_value = "battery capacity not stated in the KB")]
        pub capacity: Quantity<f64>,
    }

    /// Electric motors for submerged propulsion (driven by the battery bank).
    /// Rated power is not stated in the KB.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC (electric motor data not in verified passages)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotors {
        #[sysml::port]
        pub power_in: Conjugated<ElectricalPowerPort>,
        #[sysml::attr(unit = "W", tbd_value = "electric motor rated power not stated in the KB")]
        pub rated_power: Quantity<f64>,
    }

    /// Torpedo tube set: four bow tubes and one stern tube, 53.3 cm (0.5334 m) diameter.
    /// Two external spare torpedoes in watertight containers.
    /// Provenance: Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTubeSet {
        #[sysml::attr(default = 5.0, dimensionless)]
        pub tube_count: f64,
        #[sysml::attr(default = 2.0, dimensionless)]
        pub external_spare_count: f64,
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub tube_diameter: Quantity<f64>,
    }

    /// G7a(TI) steam-powered straight-running torpedo: 533.4 mm diameter, 7163 mm length,
    /// 1538 kg prepared for launch; 40 kn (20.5778 m/s) setting with 7500 m maximum running distance.
    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7a {
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        #[sysml::attr(unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub mass: Quantity<f64>,
        #[sysml::attr(unit = "m/s", default = 20.5778)]
        pub max_speed: Quantity<f64>,
        #[sysml::attr(unit = "m", default = 7500.0)]
        pub max_range: Quantity<f64>,
    }

    /// G7e electric torpedo: 533.4 mm diameter, about 7.2 m length, 60-72 kW electric motors,
    /// lead-acid batteries. Speed and range are not in the verified passages.
    /// Provenance: G7e torpedo
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7e {
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        #[sysml::attr(unit = "m", default = 7.2)]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "W", default = 60000.0)]
        pub motor_power_min: Quantity<f64>,
        #[sysml::attr(unit = "W", default = 72000.0)]
        pub motor_power_max: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 quick-firing deck gun, mounted forward of the conning tower.
    /// 776 kg, overall length 3.985 m, 88 mm calibre, 9.5 kg projectile, 700 m/s muzzle velocity,
    /// nominal ammunition allowance of 220 rounds. Removed from most boats from end of 1942.
    /// Provenance: 8.8 cm SK C/35 naval gun › Description; 8.8 cm SK C/35 naval gun › History › Naval guns
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGunSKC35 {
        #[sysml::attr(unit = "m", default = 0.088)]
        pub caliber: Quantity<f64>,
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub mass: Quantity<f64>,
        #[sysml::attr(unit = "m", default = 3.985)]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(unit = "kg", default = 9.5)]
        pub projectile_mass: Quantity<f64>,
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
        #[sysml::attr(default = 220.0, dimensionless)]
        pub nominal_ammo_count: f64,
    }
}

/// STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing and wiring
/// the subsystems. Type VIIC is the composed configuration.
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Type VIIC system context: pressure hull, snorkel, diesel propulsion,
    /// battery and electric motors, torpedo tubes with G7a and G7e torpedoes, and the 8.8 cm deck gun.
    /// Provenance: Type VII submarine › Design; Type VII submarine › Armament
    #[sysml::part]
    #[sysml::connect(
        interface = ElectricalPowerLink,
        name = "batteryToMotors",
        from = battery.power_out,
        to = motors.power_in
    )]
    #[sysml::connect(
        interface = IntakeAirLink,
        name = "snorkelToDiesel",
        from = snorkel.air_out,
        to = diesel.air_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub diesel: DieselPropulsion,
        #[sysml::part]
        pub battery: BatteryBank,
        #[sysml::part]
        pub motors: ElectricMotors,
        #[sysml::part]
        pub torpedo_tubes: TorpedoTubeSet,
        #[sysml::part]
        pub torpedo_g7a: TorpedoG7a,
        #[sysml::part]
        pub torpedo_g7e: TorpedoG7e,
        #[sysml::part]
        pub deck_gun: DeckGunSKC35,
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
    fn snorkel_speed_requirement_is_satisfied_by_snorkel() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'VII-REQ-001'> SnorkelRaisedSpeedRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn diving_depth_gap_is_tbd_not_number() {
        // No absolute diving depth in the KB: the requirement cannot pass and must be a TBD.
        assert!(!requirements::DivingDepthRequirement::default().evaluate());
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "{tbds:#?}");
    }
}
