//! `TypeViiUboat` system model: German Type VII U-boat (focus Type VIIC, Type VIIB variant).
//! Sources: docmem KB scope `type_vii` (Wikipedia snapshots). The KB lost the Type VII spec table,
//! so class-level values not stated in verified passages are TBD.

use sysml_dsl::prelude::*;

/// Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electric power from the battery bank to the electric motors.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerItem {
        /// TBD: no battery-to-motor power figure in the verified KB passages.
        #[sysml::attr(unit = "W", tbd_value = "electric power flow not quantified in the KB")]
        pub power: Quantity<f64>,
    }

    /// Air drawn through the snorkel head valve to the diesel engines.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirIntakeItem {
        /// TBD: no snorkel air-intake pressure in the verified KB passages.
        #[sysml::attr(unit = "Pa", tbd_value = "snorkel air-intake pressure not stated in the KB")]
        pub pressure: Quantity<f64>,
    }

    /// Electric power port (directed output).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub power: ElectricPowerItem,
    }

    /// Air intake port (directed output).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirIntakePort {
        #[sysml::out_item]
        pub air: AirIntakeItem,
    }

    /// Electric power link between battery bank and electric motors.
    #[sysml::interface]
    pub struct ElectricPowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }

    /// Snorkel air link from the snorkel head to the diesel engines.
    #[sysml::interface]
    pub struct SnorkelAirLink {
        #[sysml::end]
        pub source: AirIntakePort,
        #[sysml::end]
        pub sink: Conjugated<AirIntakePort>,
    }
}

/// Layer 2 (`TypeViiUboatRequirements`): requirements with document provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Requirement: with snorkels raised, U-boats are limited to six knots (converted to m/s).
    #[sysml::requirement(id = "SNK-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): 'U-boats with their snorkels raised were limited to six knots'")]
    #[sysml::require_constraint(measured_snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedRequirement {
        /// Source: Submarine snorkel › Operational limitations (line 25): "limited to six knots" (6 kn = 3.0867 m/s).
        #[sysml::attr(default = 3.0867, unit = "m/s")]
        pub max_snorkel_speed: Quantity<f64>,
        /// EVIDENCE: measured snorkel-raised speed, supplied by a test case.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_snorkel_speed: Quantity<f64>,
    }

    /// Requirement: the boat is capable of operating at depths of up to 230 m.
    #[sysml::requirement(id = "DEP-REQ-001")]
    #[sysml::rationale("Source: German submarine U-47 (1938) › Design (line 11): 'The boat was capable of operating at depths of up to 230 m.'")]
    #[sysml::require_constraint(max_operating_depth <= measured_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthRequirement {
        /// Source: German submarine U-47 (1938) › Design (line 11): "capable of operating at depths of up to 230 m".
        #[sysml::attr(default = 230.0, unit = "m")]
        pub max_operating_depth: Quantity<f64>,
        /// EVIDENCE: measured operating depth capability, supplied by a test or verification case.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }
}

/// Layer 3 (`TypeViiUboatSubsystems`): reusable part definitions and boat instances.
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Type VII submarine › Design (line 11)
    /// Single-hull design: the outer hull is also the pressure hull.
    #[sysml::part]
    #[sysml::satisfy(req = OperatingDepthRequirement, id = "DEP-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {}

    /// Provenance: German submarine U-47 (1938) › Design (line 11)
    /// Two Germaniawerft F46 supercharged diesel engines for surface running.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngineSet {
        #[sysml::port]
        pub air_in: Conjugated<AirIntakePort>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "two Germaniawerft F46 four-stroke, six-cylinder supercharged diesel engines"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub engine_count: f64,
        /// Source: German submarine U-47 (1938) › Design (line 11): "producing a total of 2800 to 3200 PS" (2800 PS = 2.0594 MW)
        #[sysml::attr(default = 2059400.0, unit = "W")]
        pub surface_power_min: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "producing a total of 2800 to 3200 PS" (3200 PS = 2.3536 MW)
        #[sysml::attr(default = 2353600.0, unit = "W")]
        pub surface_power_max: Quantity<f64>,
    }

    /// Provenance: German submarine U-47 (1938) › Design (line 11)
    /// Two AEG double-acting electric motors for submerged running.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotorSet {
        #[sysml::port]
        pub power_in: Conjugated<ElectricPowerPort>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "two AEG GU 460/8-276 double-acting electric motors"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub motor_count: f64,
        /// Source: German submarine U-47 (1938) › Design (line 11): "producing a total of 750 PS" (750 PS = 551.6 kW)
        #[sysml::attr(default = 551600.0, unit = "W")]
        pub total_power: Quantity<f64>,
    }

    /// Provenance: German submarine U-47 (1938) › Design (line 11)
    /// Battery bank feeding the electric motors. Capacity is not in the verified KB passages.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryBank {
        #[sysml::port]
        pub power_out: ElectricPowerPort,
        /// TBD: battery capacity not stated in the verified KB passages.
        #[sysml::attr(unit = "J", tbd_value = "battery capacity not stated in the KB excerpts")]
        pub capacity: Quantity<f64>,
    }

    /// Provenance: Submarine snorkel › Operational limitations (line 25)
    /// Snorkel mast letting the diesels run while submerged.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedRequirement, id = "SNK-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: AirIntakePort,
    }

    /// Provenance: Type VII submarine › Armament (line 21)
    /// Bow and stern 53.3 cm torpedo tubes.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTubeSet {
        /// Source: Type VII submarine › Armament (line 21): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(default = 0.533, unit = "m")]
        pub tube_diameter: Quantity<f64>,
        /// Source: Type VII submarine › Armament (line 21): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(default = 4.0, dimensionless)]
        pub bow_tube_count: f64,
        /// Source: Type VII submarine › Armament (line 21): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub stern_tube_count: f64,
    }

    /// Provenance: 8.8 cm SK C/35 naval gun › Description (line 7)
    /// Deck gun for finishing ships and stop-and-search actions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "fired a 9.5 kg projectile 88 mm in diameter"
        #[sysml::attr(default = 0.088, unit = "m")]
        pub caliber: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The gun weighed 776 kg"
        #[sysml::attr(default = 776.0, unit = "kg")]
        pub gun_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "overall length of 3.985 m"
        #[sysml::attr(default = 3.985, unit = "m")]
        pub gun_length: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "fired a 9.5 kg projectile"
        #[sysml::attr(default = 9.5, unit = "kg")]
        pub projectile_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "muzzle velocity of 700 m/s"
        #[sysml::attr(default = 700.0, unit = "m/s")]
        pub muzzle_velocity: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "one 8.8 cm SK C/35 naval gun, 220 rounds"
        #[sysml::attr(default = 220.0, dimensionless)]
        pub round_count: f64,
    }

    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo (line 97)
    /// Common torpedo base: running speed 30 kn (15.4333 m/s); range varies by variant.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct Torpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Speed: 30 kn"
        #[sysml::attr(default = 15.4333, unit = "m/s")]
        pub running_speed: Quantity<f64>,
        /// TBD: running range is given per variant (G7a and G7e), redefined on each specialization.
        #[sysml::attr(unit = "m", tbd_value = "varies by torpedo variant")]
        pub running_range: Quantity<f64>,
    }

    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo (line 97)
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "7163 mm"
        #[sysml::attr(default = 7.163, unit = "m")]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "533.4 mm (21")"
        #[sysml::attr(default = 0.5334, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "1538 kg"
        #[sysml::attr(default = 1538.0, unit = "kg")]
        pub mass: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "12000 m (30 kn)"
        #[sysml::attr(redefines = "runningRange", default = 12000.0, unit = "m")]
        pub running_range: Quantity<f64>,
    }

    /// Provenance: G7e torpedo › G7e(TII) (line 9)
    /// Electric torpedo: quieter, but shorter range than the G7a.
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo › G7e(TII) (line 9): "shorter range of 5000 m and slower speed at 30 kn"
        #[sysml::attr(redefines = "runningRange", default = 5000.0, unit = "m")]
        pub running_range: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Design (line 11) and Armament (line 21)
    /// Abstract shared Type VII hardware: every Type VII class and boat reuses this composition.
    #[sysml::part(abstract)]
    #[sysml::connect(
        interface = ElectricPowerLink,
        name = "batteryToMotors",
        from = batteries.power_out,
        to = motors.power_in,
        tbd = "battery-to-motor path and battery charging are not described in the verified KB passages"
    )]
    #[sysml::connect(
        interface = SnorkelAirLink,
        name = "snorkelToDiesels",
        from = snorkel.air_out,
        to = diesels.air_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiSubmarine {
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part]
        pub diesels: DieselEngineSet,
        #[sysml::part]
        pub motors: ElectricMotorSet,
        #[sysml::part]
        pub batteries: BatteryBank,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub tubes: TorpedoTubeSet,
        #[sysml::part]
        pub deck_gun: DeckGun,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): standard G7a(TI) torpedo load.
        #[sysml::part]
        pub torpedo_g7a: G7aTorpedo,
        /// Source: G7e torpedo › G7e(TII) (line 9): electric G7e(TII) torpedo, also in service.
        #[sysml::part]
        pub torpedo_g7e: G7eTorpedo,
        /// Source: German submarine U-47 (1938) › Design (line 11): "fourteen torpedoes"
        #[sysml::attr(default = 14.0, dimensionless)]
        pub torpedo_load_count: f64,
        /// TBD: the Type VII class displacement table is missing from the KB; boat values are on the boat parts.
        #[sysml::attr(unit = "kg", tbd_value = "Type VII class displacement table lost from the KB")]
        pub class_standard_displacement: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat")]
        pub surfaced_displacement: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat")]
        pub submerged_displacement: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub total_length: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub pressure_hull_length: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub beam: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub height: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub draught: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat")]
        pub max_surface_speed: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat")]
        pub max_submerged_speed: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub surfaced_range: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub submerged_range: Quantity<f64>,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(dimensionless, tbd_value = "varies by boat")]
        pub crew_min_count: f64,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(dimensionless, tbd_value = "varies by boat")]
        pub crew_max_count: f64,
        /// TBD: varies by boat; each boat redefines it from its article.
        #[sysml::attr(dimensionless, tbd_value = "varies by boat")]
        pub ships_sunk_count: f64,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIB (line 39)
    #[sysml::part]
    #[sysml::specializes(TypeViiSubmarine)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBSubmarine {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "the hull was extended by 2 m"
        #[sysml::attr(default = 2.0, unit = "m")]
        pub hull_extension_length: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIC (line 47)
    /// Type VIIC: diesel-powered air compressor replaced an electrical one; see VIIC/41 and VIIC/42 in the KB.
    #[sysml::part]
    #[sysml::specializes(TypeViiSubmarine)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiCSubmarine {}

    /// Provenance: German submarine U-47 (1938) › Design (line 11); service: line 3
    /// Type VIIB boat, commissioned 17 December 1938 under Günther Prien.
    #[sysml::part]
    #[sysml::specializes(TypeViiBSubmarine)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "displacement of 753 t when at the surface"
        #[sysml::attr(redefines = "surfacedDisplacement", default = 753000.0, unit = "kg")]
        pub surfaced_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "857 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", default = 857000.0, unit = "kg")]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a total length of 66.50 m"
        #[sysml::attr(redefines = "totalLength", default = 66.5, unit = "m")]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a pressure hull length of 48.80 m"
        #[sysml::attr(redefines = "pressureHullLength", default = 48.8, unit = "m")]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", default = 6.2, unit = "m")]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a height of 9.50 m"
        #[sysml::attr(redefines = "height", default = 9.5, unit = "m")]
        pub height: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a draught of 4.74 m"
        #[sysml::attr(redefines = "draught", default = 4.74, unit = "m")]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "maximum surface speed of 17.9 kn" (9.2086 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", default = 9.2086, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "maximum submerged speed of 8 kn" (4.1156 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", default = 4.1156, unit = "m/s")]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "8700 nmi at 10 kn" (8700 nmi = 16112400 m)
        #[sysml::attr(redefines = "surfacedRange", default = 16112400.0, unit = "m")]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "90 nmi at 4 kn" (90 nmi = 166680 m)
        #[sysml::attr(redefines = "submergedRange", default = 166680.0, unit = "m")]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a complement of between forty-four and sixty"
        #[sysml::attr(redefines = "crewMinCount", default = 44.0, dimensionless)]
        pub crew_min_count: f64,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a complement of between forty-four and sixty"
        #[sysml::attr(redefines = "crewMaxCount", default = 60.0, dimensionless)]
        pub crew_max_count: f64,
        /// Source: German submarine U-47 (1938) › Service history (line 3): "sank a total of 31 enemy vessels"
        #[sysml::attr(redefines = "shipsSunkCount", default = 31.0, dimensionless)]
        pub ships_sunk_count: f64,
    }

    /// Provenance: German submarine U-96 (1940) › Design (line 9); service: line 3
    /// Type VIIC boat, commissioned 14 September 1940 under Heinrich Lehmann-Willenbrock.
    #[sysml::part]
    #[sysml::specializes(TypeViiCSubmarine)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "displacement of 769 t when at the surface"
        #[sysml::attr(redefines = "surfacedDisplacement", default = 769000.0, unit = "kg")]
        pub surfaced_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", default = 871000.0, unit = "kg")]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a total length of 67.10 m"
        #[sysml::attr(redefines = "totalLength", default = 67.1, unit = "m")]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m"
        #[sysml::attr(redefines = "pressureHullLength", default = 50.5, unit = "m")]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", default = 6.2, unit = "m")]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a height of 9.60 m"
        #[sysml::attr(redefines = "height", default = 9.6, unit = "m")]
        pub height: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a draught of 4.74 m"
        #[sysml::attr(redefines = "draught", default = 4.74, unit = "m")]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "maximum surface speed of 17.7 kn" (9.1057 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", default = 9.1057, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "maximum submerged speed of 7.6 kn" (3.9098 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", default = 3.9098, unit = "m/s")]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "8500 nmi at 10 kn" (8500 nmi = 15742000 m)
        #[sysml::attr(redefines = "surfacedRange", default = 15742000.0, unit = "m")]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "80 nmi at 4 kn" (80 nmi = 148160 m)
        #[sysml::attr(redefines = "submergedRange", default = 148160.0, unit = "m")]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a complement of between forty-four and sixty"
        #[sysml::attr(redefines = "crewMinCount", default = 44.0, dimensionless)]
        pub crew_min_count: f64,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a complement of between forty-four and sixty"
        #[sysml::attr(redefines = "crewMaxCount", default = 60.0, dimensionless)]
        pub crew_max_count: f64,
        /// Source: German submarine U-96 (1940) › Service history (line 3): "sinking 27 ships"
        #[sysml::attr(redefines = "shipsSunkCount", default = 27.0, dimensionless)]
        pub ships_sunk_count: f64,
    }
}

/// Layer 4 (`TypeViiUboatContext`): single top-level context composing the boat instances.
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level Type VII context: the two modelled boats (U-47 Type VIIB, U-96 Type VIIC).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub u47: U47,
        #[sysml::part]
        pub u96: U96,
    }
}

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules into one model.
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
    fn snorkel_requirement_is_satisfied_and_gaps_are_tbds() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("satisfy requirement"));
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "known gaps must be listed as TBDs");
    }
}
