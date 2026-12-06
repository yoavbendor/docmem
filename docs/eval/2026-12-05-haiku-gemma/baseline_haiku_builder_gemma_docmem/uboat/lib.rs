//! `TypeViiUboat` system model (German Type VII U-boat, focus Type VIIC with Type VIIB variant
//! details), built from verified passages of the `type_vii_subset` docmem knowledge base.
//!
//! Layered structure:
//! 1. `TypeViiUboatTypes`        - payload items, ports, interfaces.
//! 2. `TypeViiUboatRequirements` - requirements with document provenance.
//! 3. `TypeViiUboatSubsystems`   - reusable part definitions with requirement satisfaction.
//! 4. `TypeViiUboatContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! Gaps are TBDs, never invented values: no diving depth, electric motor power, submarine
//! battery data, or G7a range/speed is stated in the verified passages.

use sysml_dsl::prelude::*;

/// Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Gas pressure carried by the snorkel air/exhaust path.
    /// Provenance: Submarine snorkel › Operational limitations
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct GasItem {
        #[sysml::attr(default = 0.0, unit = "Pa")]
        pub pressure: Quantity<f64>,
    }

    /// Directed gas output port (connect to `Conjugated<GasPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct GasPort {
        #[sysml::out_item]
        pub gas: GasItem,
    }

    /// Typed interface carrying snorkel gas (air intake / exhaust venting) to the diesel engine.
    /// Provenance: Submarine snorkel › Operational limitations ("draw in and vent gases").
    #[sysml::interface]
    pub struct SnorkelGasLink {
        #[sysml::end]
        pub source: GasPort,
        #[sysml::end]
        pub sink: Conjugated<GasPort>,
    }
}

/// Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// U-boats with their snorkels raised shall be limited to six knots to avoid damaging or breaking the tube.
    /// (6 kn = 3.0867 m/s, using 1 kn = 0.514444 m/s.)
    #[sysml::requirement(id = "UBOAT-SNORKEL-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations")]
    #[sysml::require_constraint(snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedLimit {
        /// LIMIT: six knots, snorkel raised.
        #[sysml::attr(default = 3.0867, unit = "m/s")]
        pub max_snorkel_speed: Quantity<f64>,
        /// EVIDENCE: measured boat speed with snorkel raised; supplied by a test / verification case.
        #[sysml::attr(unit = "m/s", evidence)]
        pub snorkel_speed: Quantity<f64>,
    }

    /// Diving depth limit of the pressure hull.
    /// The verified KB gives only a relative gain (VIIC/41 diving depth increased by 20% via
    /// 18.5 mm to 21 mm hull plate), not an absolute depth.
    #[sysml::requirement(id = "UBOAT-DEPTH-001")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (diving depth increase; no absolute depth stated)")]
    #[sysml::tbd(
        reason = "absolute diving depth limit not stated in verified KB passages",
        resolve_by = "preliminary"
    )]
    #[sysml::require_constraint(measured_diving_depth <= max_diving_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingDepthLimit {
        /// LIMIT: not stated in the source, so no number.
        #[sysml::attr(unit = "m", tbd_value = "absolute diving depth not stated in verified KB passages")]
        pub max_diving_depth: Quantity<f64>,
        /// EVIDENCE: measured diving depth; supplied by a test / verification case.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_diving_depth: Quantity<f64>,
    }
}

/// Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints.
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Single-hull pressure hull (outer hull is also the pressure hull), with dive time and hull sizing.
    /// Provenance: Type VII submarine › Design; Type VII submarine › Subclasses › Type VIIC; Type VIIB; Type VIIC/41
    #[sysml::part]
    #[sysml::satisfy(req = DivingDepthLimit, id = "UBOAT-DEPTH-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Type VIIC hull plate thickness, 18.5 mm (raised to 21 mm in Type VIIC/41).
        #[sysml::attr(default = 0.0185, unit = "m")]
        pub plate_thickness: Quantity<f64>,
        /// Stated diving time of the Type VII (about 30 seconds).
        #[sysml::attr(default = 30.0, unit = "s")]
        pub dive_time: Quantity<f64>,
        /// Diving depth: not stated in verified passages.
        #[sysml::attr(unit = "m", tbd_value = "absolute diving depth not stated in verified KB passages")]
        pub diving_depth: Quantity<f64>,
        /// Type VIIC full frame section added in the control room for a sonar room (0.6 m).
        #[sysml::attr(default = 0.6, unit = "m")]
        pub vii_c_frame_section: Quantity<f64>,
        /// Type VIIB hull extension to increase internal fuel storage (2 m).
        #[sysml::attr(default = 2.0, unit = "m")]
        pub vii_b_hull_extension: Quantity<f64>,
        /// Type VIIB standard displacement (500 t rising to 517 t; upper value 517 t).
        #[sysml::attr(default = 517000.0, unit = "kg")]
        pub vii_b_standard_displacement: Quantity<f64>,
    }

    /// Diesel engine of the diesel-electric propulsion plant.
    /// Provenance: Type VII submarine › Subclasses › Type VIIB (Two types of diesel engines); Type VIIC
    /// MAN M6V40/46 2800 bhp = 2.088e6 W (1 bhp = 745.7 W); Germaniawerft F46 3200 bhp = 2.386e6 W (alternative).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        /// Rated power of the MAN M6V40/46 (2800 bhp).
        #[sysml::attr(default = 2088000.0, unit = "W")]
        pub rated_power: Quantity<f64>,
        /// Top speed of MAN-powered Type VIIC boats (17 kn = 8.7456 m/s).
        #[sysml::attr(default = 8.7456, unit = "m/s")]
        pub reference_top_speed: Quantity<f64>,
        #[sysml::port]
        pub gas_in: Conjugated<GasPort>,
    }

    /// Electric motors of the submerged propulsion plant (two electrical engines in the electrical engine compartment).
    /// Provenance: Type VII submarine › Armament (aft torpedo tube located between the two electrical engines)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::attr(default = 2.0, dimensionless)]
        pub motor_count: f64,
        /// Motor power: not stated in verified passages (the 60-72 kW figures belong to the G7e torpedo).
        #[sysml::attr(unit = "W", tbd_value = "submarine electric motor power not stated in verified KB passages")]
        pub rated_power: Quantity<f64>,
    }

    /// Snorkel: draws in air and vents diesel exhaust with the boat submerged.
    /// Provenance: Submarine snorkel › Operational limitations
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedLimit, id = "UBOAT-SNORKEL-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub gas_out: GasPort,
    }

    /// Torpedo armament: four bow and one stern 53.3 cm tubes plus stowed spares.
    /// Provenance: Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTubeSet {
        #[sysml::attr(default = 4.0, dimensionless)]
        pub bow_tube_count: f64,
        #[sysml::attr(default = 1.0, dimensionless)]
        pub stern_tube_count: f64,
        #[sysml::attr(default = 5.0, dimensionless)]
        pub loaded_torpedo_count: f64,
        /// Internal spares: four below the inner deck in the forward compartment plus two in cradles on the inner deck
        /// (two further spares are carried in external watertight containers).
        #[sysml::attr(default = 6.0, dimensionless)]
        pub internal_spare_torpedo_count: f64,
        /// Tube caliber 53.3 cm.
        #[sysml::attr(default = 0.533, unit = "m")]
        pub tube_caliber: Quantity<f64>,
    }

    /// G7e electric torpedo (standard electric torpedo of the U-boat fleet).
    /// Provenance: G7e torpedo (overview; G7e(TII) subsection)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// 533.4 mm diameter.
        #[sysml::attr(default = 0.5334, unit = "m")]
        pub diameter: Quantity<f64>,
        /// About 7.2 m length.
        #[sysml::attr(default = 7.2, unit = "m")]
        pub length: Quantity<f64>,
        /// Warhead main charge: stated 250-280 kg by type; lower bound given.
        #[sysml::attr(default = 250.0, unit = "kg")]
        pub warhead_mass: Quantity<f64>,
        /// Electric motor power: stated 60-72 kW by type; lower bound given.
        #[sysml::attr(default = 60000.0, unit = "W")]
        pub motor_power: Quantity<f64>,
        /// G7e(TII) range 5000 m.
        #[sysml::attr(default = 5000.0, unit = "m")]
        pub tii_range: Quantity<f64>,
        /// G7e(TII) speed 30 kn = 15.4333 m/s.
        #[sysml::attr(default = 15.4333, unit = "m/s")]
        pub tii_speed: Quantity<f64>,
    }

    /// G7a wet-heater steam-driven torpedo, the other torpedo carried by Type VII boats.
    /// Provenance: G7e torpedo (comparison with G7a wet-heater steam-driven torpedo)
    #[sysml::part]
    #[sysml::tbd(
        reason = "G7a range and speed are not stated in verified KB passages",
        resolve_by = "preliminary"
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Propulsion type as stated: wet-heater steam-driven.
        #[sysml::attr(tbd_value = "G7a range not stated in verified KB passages", unit = "m")]
        pub range: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 quick-firing deck gun (45 caliber, vertical sliding-block breech).
    /// Provenance: 8.8 cm SK C/35 naval gun › Description; Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Gun weight 776 kg.
        #[sysml::attr(default = 776.0, unit = "kg")]
        pub gun_mass: Quantity<f64>,
        /// Overall length 3.985 m.
        #[sysml::attr(default = 3.985, unit = "m")]
        pub overall_length: Quantity<f64>,
        /// Caliber 88 mm.
        #[sysml::attr(default = 0.088, unit = "m")]
        pub caliber: Quantity<f64>,
        /// Projectile mass 9.5 kg.
        #[sysml::attr(default = 9.5, unit = "kg")]
        pub projectile_mass: Quantity<f64>,
        /// Muzzle velocity 700 m/s.
        #[sysml::attr(default = 700.0, unit = "m/s")]
        pub muzzle_velocity: Quantity<f64>,
        /// Useful life 12000 effective full charges per barrel.
        #[sysml::attr(default = 12000.0, dimensionless)]
        pub barrel_life_count: f64,
    }

    /// Type VIIB saddle tanks carrying fuel (Type VIIC used its saddle space for buoyancy instead).
    /// Provenance: Type VII submarine › Subclasses › Type VIIB
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaddleTankFuel {
        /// 40 t of fuel.
        #[sysml::attr(default = 40000.0, unit = "kg")]
        pub fuel_mass: Quantity<f64>,
        /// Range 2500 nmi = 4.63e6 m (1 nmi = 1852 m).
        #[sysml::attr(default = 4630000.0, unit = "m")]
        pub range: Quantity<f64>,
        /// Reference speed for the stated range: 10 kn = 5.1444 m/s.
        #[sysml::attr(default = 5.1444, unit = "m/s")]
        pub reference_speed: Quantity<f64>,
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

    /// Top-level Type VII U-boat context: composes the pressure hull, propulsion, snorkel,
    /// torpedo armament, deck gun and Type VIIB fuel tanks.
    #[sysml::part]
    #[sysml::connect(
        interface = SnorkelGasLink,
        name = "snorkelToDieselIntake",
        from = snorkel.gas_out,
        to = diesel_engine.gas_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part]
        pub diesel_engine: DieselEngine,
        #[sysml::part]
        pub electric_motor: ElectricMotor,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub torpedo_tubes: TorpedoTubeSet,
        #[sysml::part]
        pub g7e_torpedo: G7eTorpedo,
        #[sysml::part]
        pub g7a_torpedo: G7aTorpedo,
        #[sysml::part]
        pub deck_gun: DeckGun,
        #[sysml::part]
        pub saddle_tank_fuel: SaddleTankFuel,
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
    fn snorkel_limit_and_depth_requirements_are_emitted_and_satisfied() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'UBOAT-SNORKEL-001'> SnorkelSpeedLimit"));
        assert!(sysml.contains("requirement def <'UBOAT-DEPTH-001'> DivingDepthLimit"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn unstated_values_are_tbds_not_numbers() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "expected TBD entries for unstated values");
    }
}
