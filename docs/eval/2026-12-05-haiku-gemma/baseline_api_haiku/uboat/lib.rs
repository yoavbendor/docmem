//! `TypeViiUboat` system model (Type VIIC focus, Type VIIB noted where sources distinguish it).
//!
//! Layered structure:
//! 1. `TypeViiUboatTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `TypeViiUboatRequirements` - requirements with document provenance.
//! 3. `TypeViiUboatSubsystems`   - reusable part definitions (the "boxes"), each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `TypeViiUboatContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! Source note: the KB lost the Wikipedia Type VII specification table, so the VIIC absolute
//! diving depth, VIIC electric motor rating, battery capacity and G7e motor power are open (TBD).

use sysml_dsl::prelude::*;

/// Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power item carried from the battery to an electric motor.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        #[sysml::attr(default = 0.0, unit = "W")]
        pub power: Quantity<f64>,
    }

    /// Snorkel air item: air drawn through the snorkel head valve to the diesel intake.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct SnorkelAir {
        #[sysml::attr(default = 0.0, unit = "Pa")]
        pub pressure: Quantity<f64>,
    }

    /// Directed electrical power output port (connect to `Conjugated<ElectricPowerPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Directed snorkel air output port (connect to `Conjugated<SnorkelAirPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct SnorkelAirPort {
        #[sysml::out_item]
        pub air: SnorkelAir,
    }

    /// Interface carrying electrical power from battery to electric motor.
    #[sysml::interface]
    pub struct ElectricPowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }

    /// Interface carrying snorkel air to the diesel engine intake.
    #[sysml::interface]
    pub struct SnorkelAirLink {
        #[sysml::end]
        pub source: SnorkelAirPort,
        #[sysml::end]
        pub sink: Conjugated<SnorkelAirPort>,
    }
}

/// Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// U-boats with their snorkels raised shall be limited to six knots (about 3.087 m/s) to avoid
    /// damaging or breaking the snorkel tube.
    #[sysml::requirement(id = "TYPE-VII-REQ-001")]
    #[sysml::rationale("Source: Type VII submarine › Submarine snorkel › Operational limitations (six knots, converted to SI)")]
    #[sysml::require_constraint(measured_speed <= max_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelRaisedSpeedReq {
        /// LIMIT: 6 kn converted to SI (1 kn = 0.514444 m/s).
        #[sysml::attr(default = 3.087, unit = "m/s")]
        pub max_speed: Quantity<f64>,
        /// EVIDENCE: measured speed with snorkel raised; supplied by a test or trial record.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_speed: Quantity<f64>,
    }

    /// A Type VII U-boat shall complete its dive within the design diving time of 30 seconds.
    #[sysml::requirement(id = "TYPE-VII-REQ-002")]
    #[sysml::rationale("Source: Type VII submarine › Design (very short diving time of 30 seconds)")]
    #[sysml::require_constraint(measured_diving_time <= max_diving_time)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingTimeReq {
        /// LIMIT: design diving time of 30 seconds.
        #[sysml::attr(default = 30.0, unit = "s")]
        pub max_diving_time: Quantity<f64>,
        /// EVIDENCE: measured diving time; supplied by a trial record.
        #[sysml::attr(unit = "s", evidence)]
        pub measured_diving_time: Quantity<f64>,
    }

    /// The Type VII pressure hull shall reach at least the design diving depth.
    #[sysml::requirement(id = "TYPE-VII-REQ-003")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (diving depth raised by hull thickening); absolute depth not stated in KB")]
    #[sysml::tbd(
        reason = "absolute diving depth not stated in verified KB passages (only a relative +20% for VIIC/41)",
        resolve_by = "preliminary"
    )]
    #[sysml::require_constraint(measured_depth >= min_diving_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingDepthReq {
        /// LIMIT: absolute design diving depth not given in the KB.
        #[sysml::attr(unit = "m", tbd_value = "absolute design diving depth not stated in KB (VIIC/41 gives +20% over VIIC only)")]
        pub min_diving_depth: Quantity<f64>,
        /// EVIDENCE: measured test depth; supplied by a test record.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_depth: Quantity<f64>,
    }
}

/// Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`).
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Type VII submarine › Design; Type VII submarine › Subclasses › Type VIIC.
    /// Single-hull design: the outer hull is the pressure hull. Plate thickness 18.5 mm for VIIC
    /// (raised to 21 mm in VIIC/41). Fuel stored mostly inside the pressure hull.
    #[sysml::part]
    #[sysml::satisfy(req = DivingTimeReq, id = "TYPE-VII-REQ-002")]
    #[sysml::satisfy(req = DivingDepthReq, id = "TYPE-VII-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        #[sysml::attr(default = 0.0185, unit = "m")]
        pub plate_thickness: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIC (MAN M6V40/46 2800 bhp, 17 kn).
    /// 2800 bhp converted at 745.7 W/hp (about 2.088 MW); 17 kn converted to 8.7455 m/s.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::port]
        pub air_in: Conjugated<SnorkelAirPort>,
        #[sysml::attr(default = 2088000.0, unit = "W")]
        pub rated_power: Quantity<f64>,
        #[sysml::attr(default = 8.7455, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIC. Submerged electric propulsion.
    /// The VIIC motor rating is not stated in verified passages (open).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::port]
        pub power_in: Conjugated<ElectricPowerPort>,
        #[sysml::attr(unit = "W", tbd_value = "Type VIIC electric motor rating not stated in verified KB passages")]
        pub rated_power: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIC. Battery for submerged propulsion.
    /// Battery capacity and chemistry are not stated in verified passages (open).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        #[sysml::port]
        pub power_out: ElectricPowerPort,
        #[sysml::attr(unit = "J", tbd_value = "battery capacity not stated in verified KB passages")]
        pub capacity: Quantity<f64>,
    }

    /// Provenance: Submarine snorkel › Operational limitations; Type VII submarine › Subclasses.
    /// Snorkel allows diesel operation while submerged. Raised snorkel limits speed to six knots.
    /// Exhaust could be seen on the surface up to about 4.5 km.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelRaisedSpeedReq, id = "TYPE-VII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: SnorkelAirPort,
        #[sysml::attr(default = 4500.0, unit = "m")]
        pub exhaust_visibility_range: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Armament. Four bow and one stern 53.3 cm torpedo tubes;
    /// five torpedoes carried in tubes, two spares carried in external containers.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoArmament {
        #[sysml::attr(default = 4.0, dimensionless)]
        pub bow_tube_count: f64,
        #[sysml::attr(default = 1.0, dimensionless)]
        pub stern_tube_count: f64,
        #[sysml::attr(default = 2.0, dimensionless)]
        pub external_spare_count: f64,
        #[sysml::attr(default = 0.533, unit = "m")]
        pub tube_diameter: Quantity<f64>,
    }

    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo. Steam (wet-heater) torpedo.
    /// Speed 40 kn converted to 20.58 m/s; 7163 mm length.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        #[sysml::attr(default = 0.5334, unit = "m")]
        pub diameter: Quantity<f64>,
        #[sysml::attr(default = 7.163, unit = "m")]
        pub length: Quantity<f64>,
        #[sysml::attr(default = 1538.0, unit = "kg")]
        pub mass: Quantity<f64>,
        #[sysml::attr(default = 20.58, unit = "m/s")]
        pub speed_40kn: Quantity<f64>,
        #[sysml::attr(default = 7500.0, unit = "m")]
        pub range_at_40kn: Quantity<f64>,
    }

    /// Provenance: G7e torpedo (overview). Electric torpedo, about 7.2 m long, 533.4 mm diameter.
    /// Motor power is given only as a 60-72 kW range across versions (open).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        #[sysml::attr(default = 0.5334, unit = "m")]
        pub diameter: Quantity<f64>,
        #[sysml::attr(default = 7.2, unit = "m")]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "W", tbd_value = "G7e motor power given only as 60-72 kW range across versions")]
        pub motor_power: Quantity<f64>,
    }

    /// Provenance: 8.8 cm SK C/35 naval gun › Description; Type VII submarine › Armament.
    /// Quick-firing deck gun forward of the conning tower, 776 kg, 3.985 m overall length.
    /// Muzzle velocity 700 m/s with HE projectile; nominal allowance 220 rounds.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        #[sysml::attr(default = 0.088, unit = "m")]
        pub bore_diameter: Quantity<f64>,
        #[sysml::attr(default = 776.0, unit = "kg")]
        pub mass: Quantity<f64>,
        #[sysml::attr(default = 3.985, unit = "m")]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(default = 9.5, unit = "kg")]
        pub projectile_mass: Quantity<f64>,
        #[sysml::attr(default = 700.0, unit = "m/s")]
        pub muzzle_velocity: Quantity<f64>,
        #[sysml::attr(default = 220.0, dimensionless)]
        pub nominal_ammunition_count: f64,
    }
}

/// Layer 4 (`TypeViiUboatContext`): the single top-level context composing and wiring the subsystems.
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Provenance: Type VII submarine (Type VIIC focus). Top-level context composing the pressure
    /// hull, diesel-electric propulsion, snorkel, torpedo armament and deck gun.
    #[sysml::part]
    #[sysml::connect(
        interface = ElectricPowerLink,
        name = "batteryToMotor",
        from = battery.power_out,
        to = motor.power_in
    )]
    #[sysml::connect(
        interface = SnorkelAirLink,
        name = "snorkelToDiesel",
        from = snorkel.air_out,
        to = diesel.air_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiCSubmarine {
        #[sysml::part]
        pub hull: PressureHull,
        #[sysml::part]
        pub diesel: DieselEngine,
        #[sysml::part]
        pub motor: ElectricMotor,
        #[sysml::part]
        pub battery: Battery,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub tubes: TorpedoArmament,
        #[sysml::part]
        pub g7a: G7aTorpedo,
        #[sysml::part]
        pub g7e: G7eTorpedo,
        #[sysml::part]
        pub deck_gun: DeckGun,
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
    fn snorkel_speed_requirement_is_emitted_and_satisfied() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'TYPE-VII-REQ-001'> SnorkelRaisedSpeedReq"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn open_values_are_tbds_not_numbers() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(tbds.len() >= 3, "{tbds:#?}");
    }
}
