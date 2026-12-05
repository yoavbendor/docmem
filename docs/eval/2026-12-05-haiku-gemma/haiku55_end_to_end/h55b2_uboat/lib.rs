//! `TypeViiUboat` system model: Type VII U-boat class (VIIB / VIIC) and two boat instances (U-47, U-96).
//!
//! Layered structure:
//! 1. `TypeViiUboatTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `TypeViiUboatRequirements` - requirements with document provenance.
//! 3. `TypeViiUboatSubsystems`   - reusable part definitions (Type VII class hardware, variants, boats).
//! 4. `TypeViiUboatContext`      - ONE top-level context part composing the boat instances.

use sysml_dsl::prelude::*;

/// Layer 1 (`TypeViiUboatTypes`): electrical bus payload, port and interface shared by the propulsion parts.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power on the submarine's propulsion bus (diesel generator, battery, electric motor).
    /// Bus power level is not stated in the verified KB passages, so it is a TBD.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        #[sysml::attr(unit = "W", tbd_value = "bus power level not stated in the verified KB passages")]
        pub power: Quantity<f64>,
    }

    /// Directed electrical output port (connect to `Conjugated<ElectricalSource>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalSource {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Typed interface carrying electrical power between diesel set, battery bank and electric motors.
    #[sysml::interface]
    pub struct ElectricalBusLink {
        #[sysml::end]
        pub source: ElectricalSource,
        #[sysml::end]
        pub sink: Conjugated<ElectricalSource>,
    }
}

/// Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// The snorkel shall limit the boat to six knots with the snorkel raised.
    #[sysml::requirement(id = "TVII-REQ-SNK-01")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots\"")]
    #[sysml::require_constraint(measured_raised_speed <= max_raised_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelRaisedSpeedRequirement {
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots" (6 kn converted to SI: 6 x 0.514444 m/s).
        #[sysml::attr(unit = "m/s", default = 3.087)]
        pub max_raised_speed: Quantity<f64>,
        /// EVIDENCE: measured speed with snorkel raised; supplied by a test or trial record.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_raised_speed: Quantity<f64>,
    }

    /// The boat shall be capable of operating at depths of up to 230 m (stated for U-96 and U-47).
    #[sysml::requirement(id = "TVII-REQ-DEP-01")]
    #[sysml::rationale("Source: German submarine U-96 (1940) › Design (line 9): \"The boat was capable of operating at depths of up to 230 m.\"")]
    #[sysml::require_constraint(required_depth <= demonstrated_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthRequirement {
        /// Source: German submarine U-96 (1940) › Design (line 9): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(unit = "m", default = 230.0)]
        pub required_depth: Quantity<f64>,
        /// EVIDENCE: demonstrated operating depth from a test or trial record; no default.
        #[sysml::attr(unit = "m", evidence)]
        pub demonstrated_depth: Quantity<f64>,
    }

    /// Crash-dive time limit of 30 s, as stated in the Type VII design section (the source
    /// phrases it as an achieved result, not as a "shall"; modeled here as the limit).
    #[sysml::requirement(id = "TVII-REQ-DIV-01")]
    #[sysml::rationale("Source: Type VII submarine › Design (line 11): \"resulted in a very short diving time of 30 seconds\"")]
    #[sysml::require_constraint(measured_dive_time <= max_dive_time)]
    #[derive(Debug, Clone, Copy)]
    pub struct DiveTimeRequirement {
        /// Source: Type VII submarine › Design (line 11): "resulted in a very short diving time of 30 seconds"
        #[sysml::attr(unit = "s", default = 30.0)]
        pub max_dive_time: Quantity<f64>,
        /// EVIDENCE: measured dive time from a test or trial record; no default.
        #[sysml::attr(unit = "s", evidence)]
        pub measured_dive_time: Quantity<f64>,
    }
}

/// Layer 3 (`TypeViiUboatSubsystems`): Type VII class hardware, variants and boat instances.
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Type VII submarine › Design (line 11). Single-hull design: the outer hull is the pressure hull.
    #[sysml::part]
    #[sysml::satisfy(req = OperatingDepthRequirement, id = "TVII-REQ-DEP-01")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {}

    /// Provenance: German submarine U-47 (1938) › Design (line 13) and U-96 (1940) › Design (line 9).
    /// Two supercharged diesel engines drive the boat on the surface.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngineSet {
        #[sysml::port]
        pub bus: ElectricalSource,
        /// Source: German submarine U-47 (1938) › Design (line 13): "two Germaniawerft F46 four-stroke, six-cylinder supercharged diesel engines"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub engine_count: f64,
    }

    /// Provenance: German submarine U-47 (1938) › Design (line 13). Double-acting electric motors for submerged propulsion.
    /// The U-boat layout article states that diesel-driven motors act as generators for recharging the batteries.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotorSet {
        #[sysml::port]
        pub from_diesel: Conjugated<ElectricalSource>,
        #[sysml::port]
        pub from_battery: Conjugated<ElectricalSource>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "two AEG GU 460/8-276 double-acting electric motors"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub motor_count: f64,
    }

    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout (line 123). Battery compartments below decks.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryBank {
        #[sysml::port]
        pub bus: ElectricalSource,
        /// Source: U-boat › Interwar years (1919–1939) › U-Boat design and layout (line 123): "with a battery compartment below decks" and "with another battery compartment below decks".
        #[sysml::attr(default = 2.0, dimensionless)]
        pub battery_compartment_count: f64,
    }

    /// Provenance: Submarine snorkel › Operational limitations (line 25). Snorkel lets the diesels run while submerged.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelRaisedSpeedRequirement, id = "TVII-REQ-SNK-01")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {}

    /// Provenance: Type VII submarine › Armament (line 23). Four bow and one stern 53.3 cm torpedo tubes.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTubeSet {
        /// Source: Type VII submarine › Armament (line 23): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes."
        #[sysml::attr(default = 4.0, dimensionless)]
        pub bow_tube_count: f64,
        /// Source: Type VII submarine › Armament (line 23): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub stern_tube_count: f64,
        /// Source: Type VII submarine › Armament (line 23): "53.3 cm torpedo tubes" (53.3 cm = 0.533 m)
        #[sysml::attr(unit = "m", default = 0.533)]
        pub tube_diameter: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Armament (line 23) and 8.8 cm SK C/35 naval gun › Description (line 7).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The gun fired a 9.5 kg projectile 88 mm in diameter" (88 mm = 0.088 m)
        #[sysml::attr(unit = "m", default = 0.088)]
        pub caliber: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub gun_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "had an overall length of 3.985 m"
        #[sysml::attr(unit = "m", default = 3.985)]
        pub overall_length: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "produced muzzle velocity of 700 m/s"
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "fired a 9.5 kg projectile"
        #[sysml::attr(unit = "kg", default = 9.5)]
        pub projectile_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › History › Naval guns (line 25): "with a nominal ammunition allowance of 220 rounds"
        #[sysml::attr(default = 220.0, dimensionless)]
        pub nominal_ammo_count: f64,
    }

    /// Provenance: G7a torpedo › Design (line 11). Shared torpedo dimensions for the 533.4 mm (21") Kriegsmarine torpedoes.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoBase {
        /// Source: G7a torpedo › Design (line 11): "The G7a(TI) torpedo was 533.4 mm in diameter" (533.4 mm = 0.5334 m); G7e torpedo (line 3): "measured 533.4 mm in diameter"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Source: G7e torpedo (line 3): "about 7.2 m in length" (G7a: "7163 mm in length" in G7a torpedo › Design (line 11))
        #[sysml::attr(unit = "m", default = 7.2)]
        pub length: Quantity<f64>,
        /// Run range differs by torpedo type and version; each concrete torpedo states its own value.
        #[sysml::attr(unit = "m", tbd_value = "run range not stated for this torpedo type in the base definition")]
        pub run_range: Quantity<f64>,
    }

    /// Provenance: G7a torpedo › Design (line 11); G7a torpedo (line 3). Standard steam (wet-heater) torpedo.
    #[sysml::part]
    #[sysml::specializes(TorpedoBase)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7a {
        /// Source: G7a torpedo › Design (line 11): "7163 mm in length" (7.163 m)
        #[sysml::attr(unit = "m", default = 7.163)]
        pub torpedo_length: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub mass: Quantity<f64>,
        /// Source: G7a torpedo › Design (line 11): "7,500 m at 74 km/h (8,250 yd at 40 kt)" (40 kn = 20.578 m/s)
        #[sysml::attr(unit = "m/s", default = 20.578)]
        pub run_speed: Quantity<f64>,
        /// Source: G7a torpedo › Design (line 11): "7,500 m at 74 km/h (8,250 yd at 40 kt)"
        #[sysml::attr(redefines = "runRange", unit = "m", default = 7500.0)]
        pub run_range_g7a: Quantity<f64>,
    }

    /// Provenance: G7e torpedo (line 3). Electric torpedo used by U-boats, mainly in daytime attacks.
    #[sysml::part]
    #[sysml::specializes(TorpedoBase)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoG7e {
        /// Run range and speed differ by version (G7e(TII), (TIII), (TIIIa)); the version used on Type VII is not stated.
        #[sysml::attr(redefines = "runRange", unit = "m", tbd_value = "G7e run range differs by version (TII/TIII/TIIIa); version not stated for the Type VII class")]
        pub run_range_g7e: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Subclasses (Type VIIB line 39; Type VIIC line 47).
    /// Shared Type VII class hardware. Variants and boats specialize this part.
    /// Connections carry the propulsion bus: diesel set and battery bank feed the electric motor set.
    #[sysml::part(abstract)]
    #[sysml::satisfy(req = DiveTimeRequirement, id = "TVII-REQ-DIV-01")]
    #[sysml::connect(
        interface = ElectricalBusLink,
        name = "dieselToMotors",
        from = diesels.bus,
        to = motors.from_diesel
    )]
    #[sysml::connect(
        interface = ElectricalBusLink,
        name = "batteryToMotors",
        from = batteries.bus,
        to = motors.from_battery
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiClass {
        #[sysml::part]
        pub hull: PressureHull,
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
        #[sysml::part]
        pub g7a: TorpedoG7a,
        #[sysml::part]
        pub g7e: TorpedoG7e,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIB (line 39).
    /// Type VIIB: longer hull, saddle tanks, and internal stern tube between the two rudders.
    #[sysml::part]
    #[sysml::specializes(TypeViiClass)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "saddle tanks with 40 t of fuel added 2500 nmi of range at 10 kn" (40 t = 40000 kg)
        #[sysml::attr(unit = "kg", default = 40000.0)]
        pub saddle_tank_fuel_mass: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Subclasses › Type VIIC (line 47).
    /// Type VIIC: enlarged for a sonar room (sonar was not installed in any Type VII per the source).
    #[sysml::part]
    #[sysml::specializes(TypeViiClass)]
    #[sysml::tbd(
        reason = "Wikipedia Type VII spec table was lost from the KB; base Type VIIC displacement, dimensions and depth are not in verified passages",
        resolve_by = "preliminary"
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "the 2800 bhp MAN M6V40/46, which gave a top speed of 17 kn" (17 kn = 8.746 m/s)
        #[sysml::attr(unit = "m/s", default = 8.746)]
        pub max_surface_speed: Quantity<f64>,
    }

    /// Provenance: German submarine U-47 (1938) › Design (line 13).
    /// Type VIIB boat. Lost on her tenth patrol: departed Lorient 20 February 1941, missing 7 March 1941
    /// (German submarine U-47 (1938) › Service history › Disappearance (line 59)).
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 13): "U-47 had a displacement of 753 t when at the surface" (753 t = 753000 kg)
        #[sysml::attr(unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "857 t while submerged" (857 t = 857000 kg)
        #[sysml::attr(unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "She had a total length of 66.50 m"
        #[sysml::attr(unit = "m", default = 66.5)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a pressure hull length of 48.80 m"
        #[sysml::attr(unit = "m", default = 48.8)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a beam of 6.20 m"
        #[sysml::attr(unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a height of 9.50 m"
        #[sysml::attr(unit = "m", default = 9.5)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a draught of 4.74 m"
        #[sysml::attr(unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a maximum surface speed of 17.9 kn" (17.9 kn = 9.209 m/s)
        #[sysml::attr(unit = "m/s", default = 9.209)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a maximum submerged speed of 8 kn" (8 kn = 4.116 m/s)
        #[sysml::attr(unit = "m/s", default = 4.116)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "could operate for 90 nmi at 4 kn" (90 nmi = 166680 m)
        #[sysml::attr(unit = "m", default = 166680.0)]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "she could travel 8700 nmi at 10 kn" (8700 nmi = 16112400 m)
        #[sysml::attr(unit = "m", default = 16112400.0)]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS" (2800 PS = 2.0594e6 W)
        #[sysml::attr(unit = "W", default = 2.0594e6)]
        pub diesel_power_min: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS" (3200 PS = 2.3536e6 W)
        #[sysml::attr(unit = "W", default = 2.3536e6)]
        pub diesel_power_max: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS" (750 PS = 5.5162e5 W)
        #[sysml::attr(unit = "W", default = 5.5162e5)]
        pub motor_power: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "capable of operating at depths of up to 230 m"
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "fourteen torpedoes"
        #[sysml::attr(default = 14.0, dimensionless)]
        pub torpedo_count: f64,
    }

    /// Provenance: German submarine U-96 (1940) › Design (line 9).
    /// Type VIIC boat.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface" (769 t = 769000 kg)
        #[sysml::attr(unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged" (871 t = 871000 kg)
        #[sysml::attr(unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m"
        #[sysml::attr(unit = "m", default = 67.1)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m"
        #[sysml::attr(unit = "m", default = 50.5)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a beam of 6.20 m"
        #[sysml::attr(unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a height of 9.60 m"
        #[sysml::attr(unit = "m", default = 9.6)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a draught of 4.74 m"
        #[sysml::attr(unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "maximum surface speed of 17.7 kn" (17.7 kn = 9.106 m/s); redefines the Type VIIC class value.
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.106)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (7.6 kn = 3.910 m/s)
        #[sysml::attr(unit = "m/s", default = 3.91)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "When submerged, the boat could operate for 80 nmi at 4 kn" (80 nmi = 148160 m)
        #[sysml::attr(unit = "m", default = 148160.0)]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "when surfaced, she could travel 8500 nmi at 10 kn" (8500 nmi = 15742000 m)
        #[sysml::attr(unit = "m", default = 15742000.0)]
        pub surfaced_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "producing a total of 2800 to 3200 PS" (2800 PS = 2.0594e6 W)
        #[sysml::attr(unit = "W", default = 2.0594e6)]
        pub diesel_power_min: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "producing a total of 2800 to 3200 PS" (3200 PS = 2.3536e6 W)
        #[sysml::attr(unit = "W", default = 2.3536e6)]
        pub diesel_power_max: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "two AEG GU 460/8–27 double-acting electric motors producing a total of 750 PS" (750 PS = 5.5162e5 W)
        #[sysml::attr(unit = "W", default = 5.5162e5)]
        pub motor_power: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "fourteen torpedoes"
        #[sysml::attr(default = 14.0, dimensionless)]
        pub torpedo_count: f64,
    }
}

/// Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boat instances.
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Provenance: Type VII submarine (line 3). Top-level context: the two modeled boats.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboatSystem {
        #[sysml::part]
        pub u47: U47,
        #[sysml::part]
        pub u96: U96,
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
    fn snorkel_requirement_is_emitted_and_satisfied() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'TVII-REQ-SNK-01'> SnorkelRaisedSpeedRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn unsourced_values_are_tbds_not_numbers() {
        // The G7e run range and the Type VIIC base spec are open: they must appear in the TBD ledger.
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "expected TBD entries for unsourced values");
    }
}
