//! `TypeViiUboat` system model of the German Type VII submarine family (Type VIIC focus, Type VIIB
//! as a variant), built from Wikipedia-derived evidence in the `type_vii` docmem scope.
//!
//! Layered structure:
//! 1. `TypeViiUboatTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `TypeViiUboatRequirements` - requirements with document provenance.
//! 3. `TypeViiUboatSubsystems`   - reusable part definitions (the "boxes").
//! 4. `TypeViiUboatContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! Gaps in the sources are TBDs (`tbd_value`), never guessed numbers. Non-SI source values are
//! converted to SI and the original value is quoted in the `///` comment.

use sysml_dsl::prelude::*;

/// STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Torpedo payload carried through a torpedo tube.
    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoRound {
        #[sysml::attr(unit = "kg", evidence)]
        pub round_mass: Quantity<f64>,
    }

    /// Air drawn from the surface through the snorkel head to the diesel engines.
    /// Provenance: Submarine snorkel › History
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirFlow {
        #[sysml::attr(unit = "m^3/s", tbd_value = "air flow rate is not stated in the retrieved passages")]
        pub flow_rate: Quantity<f64>,
    }

    /// Electrical power exchanged between batteries and the electric motors.
    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        #[sysml::attr(unit = "W", evidence)]
        pub power: Quantity<f64>,
    }

    /// Mechanical power delivered by the diesel engines (or driving the motors as generators).
    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct MechanicalPower {
        #[sysml::attr(unit = "W", evidence)]
        pub power: Quantity<f64>,
    }

    /// Directed torpedo launch port on a torpedo tube bank (connect to `Conjugated<TorpedoLaunchPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoLaunchPort {
        #[sysml::out_item]
        pub round: TorpedoRound,
    }

    /// Directed air intake port of the snorkel.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct AirIntakePort {
        #[sysml::out_item]
        pub air: AirFlow,
    }

    /// Directed electrical power port of the battery.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricPowerPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Directed mechanical power port of the diesel engine.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct MechanicalPowerPort {
        #[sysml::out_item]
        pub power: MechanicalPower,
    }

    /// Abstract parent of all links between Type VII subsystems.
    #[sysml::interface(abstract)]
    pub struct TypeViiLink {}

    /// Torpedo tube bank to torpedo (fire / load path).
    #[sysml::interface]
    #[sysml::specializes(TypeViiLink)]
    pub struct TorpedoLoadLink {
        #[sysml::end]
        pub source: TorpedoLaunchPort,
        #[sysml::end]
        pub sink: Conjugated<TorpedoLaunchPort>,
    }

    /// Snorkel air supply to the diesel engine air intake.
    #[sysml::interface]
    #[sysml::specializes(TypeViiLink)]
    pub struct AirIntakeLink {
        #[sysml::end]
        pub source: AirIntakePort,
        #[sysml::end]
        pub sink: Conjugated<AirIntakePort>,
    }

    /// Battery to electric motor power path.
    #[sysml::interface]
    #[sysml::specializes(TypeViiLink)]
    pub struct ElectricPowerLink {
        #[sysml::end]
        pub source: ElectricPowerPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricPowerPort>,
    }

    /// Diesel engine to electric motor (shaft) power path.
    #[sysml::interface]
    #[sysml::specializes(TypeViiLink)]
    pub struct MechanicalPowerLink {
        #[sysml::end]
        pub source: MechanicalPowerPort,
        #[sysml::end]
        pub sink: Conjugated<MechanicalPowerPort>,
    }
}

/// STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements stated in the sources.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Snorkel-raised speed limit.
    /// Source text: "U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube."
    #[sysml::requirement(id = "TVII-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations")]
    #[sysml::require_constraint(measured_speed_snorkel_raised <= max_speed_snorkel_raised)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelRaisedSpeedLimit {
        /// LIMIT: six knots, converted to m/s (6 kn = 3.087 m/s).
        #[sysml::attr(default = 3.087, unit = "m/s")]
        pub max_speed_snorkel_raised: Quantity<f64>,
        /// EVIDENCE: measured speed, no default.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_speed_snorkel_raised: Quantity<f64>,
    }

    /// Diving time of the Type VII design.
    /// Source text: "resulted in a very short diving time of 30 seconds".
    #[sysml::requirement(id = "TVII-REQ-002")]
    #[sysml::rationale("Source: Type VII submarine › Design")]
    #[sysml::require_constraint(measured_diving_time <= max_diving_time)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingTimeLimit {
        /// LIMIT: 30 s as stated in the source.
        #[sysml::attr(default = 30.0, unit = "s")]
        pub max_diving_time: Quantity<f64>,
        /// EVIDENCE: measured diving time, no default.
        #[sysml::attr(unit = "s", evidence)]
        pub measured_diving_time: Quantity<f64>,
    }

    /// Diving-depth gain of the Type VIIC/41 hull redesign.
    /// Source text: "By increasing the thickness of the hull from 18.5 mm to 21 mm ... diving depth increased by 20%."
    #[sysml::requirement(id = "TVII-REQ-003")]
    #[sysml::rationale("Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41")]
    #[sysml::require_constraint(measured_depth_increase >= min_depth_increase)]
    #[derive(Debug, Clone, Copy)]
    pub struct DivingDepthIncreaseTarget {
        /// TARGET: 20 % diving-depth increase over the Type VIIC hull (ratio).
        #[sysml::attr(dimensionless, default = 0.2)]
        pub min_depth_increase: f64,
        /// EVIDENCE: measured depth-increase ratio, no default.
        #[sysml::attr(dimensionless, evidence)]
        pub measured_depth_increase: f64,
    }
}

/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`).
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
#[sysml::import("ScalarValues::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Abstract single-hull pressure hull (outer hull is the pressure hull; fuel stored inside it).
    /// Provenance: Type VII submarine › Design
    /// Provenance: Type VII submarine › Armament
    /// Diving time (source: "very short diving time of 30 seconds") and the 230 m operating depth and
    /// five-tube armament of the reference boats are shared by the Type VII variants.
    #[sysml::part(abstract)]
    #[sysml::satisfy(req = DivingTimeLimit, id = "TVII-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Diving time of the Type VII design (source: 30 seconds).
        #[sysml::attr(unit = "s", default = 30.0)]
        pub diving_time: Quantity<f64>,
        /// Operating depth of the reference boats U-96 and U-47 (source: "up to 230 m").
        #[sysml::attr(unit = "m", default = 230.0)]
        pub operating_depth_max: Quantity<f64>,
        /// Bow and stern torpedo tubes on the hull (source: four bow and one stern).
        #[sysml::attr(dimensionless, default = 5.0)]
        pub torpedo_tube_count: f64,
        /// Surface speed of the specific boat; each variant gives its own measured value.
        #[sysml::attr(unit = "m/s", evidence)]
        pub surface_top_speed: Quantity<f64>,
        /// Surfaced range of the specific boat; each variant gives its own value.
        #[sysml::attr(unit = "m", evidence)]
        pub surfaced_range: Quantity<f64>,
    }

    /// Type VIIC hull (reference boat U-96, 1940).
    /// Provenance: Type VII submarine › Subclasses › Type VIIC
    /// Provenance: German submarine U-96 (1940) › Design
    /// Figures of U-96: surface speed 17.7 kn (9.106 m/s), submerged speed 7.6 kn (3.910 m/s),
    /// surfaced range 8500 nmi at 10 kn (15.742e6 m), submerged range 80 nmi at 4 kn (148160 m),
    /// surface displacement 769 t, submerged 871 t.
    #[sysml::part]
    #[sysml::specializes(PressureHull)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiCHull {
        /// Hull plate thickness of the Type VIIC before the VIIC/41 change: 18.5 mm.
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub hull_thickness: Quantity<f64>,
        /// Surface speed of U-96 with F46 engines (source: 17.7 kn).
        #[sysml::attr(redefines = "surfaceTopSpeed", unit = "m/s", default = 9.106)]
        pub surface_top_speed_c: Quantity<f64>,
        /// Surfaced range of U-96 (source: 8500 nmi at 10 kn).
        #[sysml::attr(redefines = "surfacedRange", unit = "m", default = 15742000.0)]
        pub surfaced_range_c: Quantity<f64>,
        /// Submerged speed of U-96 (source: 7.6 kn).
        #[sysml::attr(unit = "m/s", default = 3.910)]
        pub submerged_top_speed: Quantity<f64>,
        /// Submerged range of U-96 (source: 80 nmi at 4 kn).
        #[sysml::attr(unit = "m", default = 148160.0)]
        pub submerged_range: Quantity<f64>,
        /// Surface displacement of U-96 (source: 769 t).
        #[sysml::attr(unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Submerged displacement of U-96 (source: 871 t).
        #[sysml::attr(unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
    }

    /// Type VIIC/41 hull: thicker pressure hull (21 mm instead of 18.5 mm) for +20 % diving depth.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41
    #[sysml::part]
    #[sysml::specializes(TypeViiCHull)]
    #[sysml::satisfy(req = DivingDepthIncreaseTarget, id = "TVII-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC41Hull {
        /// Hull thickness of the VIIC/41 (source: 21 mm).
        #[sysml::attr(redefines = "hullThickness", unit = "m", default = 0.021)]
        pub hull_thickness_c41: Quantity<f64>,
    }

    /// Type VIIB variant hull: extended hull with saddle tanks (reference boat U-47).
    /// Provenance: Type VII submarine › Subclasses › Type VIIB
    /// Provenance: German submarine U-47 (1938) › Design
    #[sysml::part]
    #[sysml::specializes(PressureHull)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBHull {
        /// Standard displacement of the Type VIIB (source: 517 t).
        #[sysml::attr(unit = "kg", default = 517000.0)]
        pub standard_displacement: Quantity<f64>,
        /// Range added by the saddle tanks (source: 2500 nmi at 10 kn).
        #[sysml::attr(unit = "m", default = 4630000.0)]
        pub saddle_tank_range_increment: Quantity<f64>,
        /// Surface speed of U-47 (source: 17.9 kn).
        #[sysml::attr(redefines = "surfaceTopSpeed", unit = "m/s", default = 9.208)]
        pub surface_top_speed_c: Quantity<f64>,
        /// Surfaced range of U-47 (source: 8700 nmi at 10 kn).
        #[sysml::attr(redefines = "surfacedRange", unit = "m", default = 16112400.0)]
        pub surfaced_range_c: Quantity<f64>,
    }

    /// Abstract diesel engine of the surface propulsion plant.
    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        /// Air supply to the engine, drawn from above the surface.
        #[sysml::port]
        pub air_in: Conjugated<AirIntakePort>,
        /// Mechanical power output to the shafts and motors.
        #[sysml::port]
        pub mech_out: MechanicalPowerPort,
    }

    /// MAN M6V40/46 diesel fitted to early Type VIIC boats.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC
    #[sysml::part]
    #[sysml::specializes(DieselEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct MannDieselEngine {
        /// 2800 bhp (source) converted with 1 bhp = 745.7 W.
        #[sysml::attr(unit = "W", default = 2088000.0)]
        pub rated_power: Quantity<f64>,
        /// Boat top speed with this engine (source: 17 kn, 8.746 m/s).
        #[sysml::attr(unit = "m/s", default = 8.746)]
        pub boat_top_speed: Quantity<f64>,
        /// Air supply inherited from DieselEngine.
        #[sysml::port(redefines)]
        pub air_in: Conjugated<AirIntakePort>,
        /// Mechanical output inherited from DieselEngine.
        #[sysml::port(redefines)]
        pub mech_out: MechanicalPowerPort,
    }

    /// Germaniawerft F46 diesel used on the later Type VIIC boats and the reference boats.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC
    #[sysml::part]
    #[sysml::specializes(DieselEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct GermaniawerftDieselEngine {
        /// 3200 bhp (source) converted with 1 bhp = 745.7 W.
        #[sysml::attr(unit = "W", default = 2386000.0)]
        pub rated_power: Quantity<f64>,
        /// Boat top speed with this engine (source: 17.7 kn, 9.106 m/s).
        #[sysml::attr(unit = "m/s", default = 9.106)]
        pub boat_top_speed: Quantity<f64>,
        /// Air supply inherited from DieselEngine.
        #[sysml::port(redefines)]
        pub air_in: Conjugated<AirIntakePort>,
        /// Mechanical output inherited from DieselEngine.
        #[sysml::port(redefines)]
        pub mech_out: MechanicalPowerPort,
    }

    /// Submerged propulsion: the electric motors driven by the batteries (or acting as generators).
    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout
    /// Power: two AEG motors totalling 750 PS (551.6 kW) on the reference boat U-96 (source: German submarine U-96 (1940) › Design).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        /// Total rated power of the motor set (750 PS, 1 PS = 735.499 W).
        #[sysml::attr(unit = "W", default = 551625.0)]
        pub total_rated_power: Quantity<f64>,
        /// Electric power input from the battery.
        #[sysml::port]
        pub power_in: Conjugated<ElectricPowerPort>,
        /// Mechanical power input from the diesel engine (motors act as generators when diesel-driven).
        #[sysml::port]
        pub mech_in: Conjugated<MechanicalPowerPort>,
    }

    /// Battery bank supplying the electric motors.
    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        /// Battery energy capacity is not stated in the retrieved passages.
        #[sysml::attr(unit = "J", tbd_value = "battery energy capacity not stated in the Type VII passages")]
        pub energy_capacity: Quantity<f64>,
        /// Electric power output to the motors.
        #[sysml::port]
        pub power_out: ElectricPowerPort,
    }

    /// Snorkel: air intake that lets the diesels run while submerged at periscope depth.
    /// Folded forward into a recess on the port side of Type VII boats.
    /// Provenance: Submarine snorkel › History
    /// Provenance: Submarine snorkel › Operational limitations
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelRaisedSpeedLimit, id = "TVII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        /// Speed limit with the snorkel raised (six knots, 3.087 m/s).
        #[sysml::attr(unit = "m/s", default = 3.087)]
        pub speed_limit_snorkel_raised: Quantity<f64>,
        /// Air supply to the diesel engine.
        #[sysml::port]
        pub air_out: AirIntakePort,
    }

    /// Bow and stern torpedo tube bank: four bow tubes and one stern tube, all 53.3 cm.
    /// Provenance: Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTubeBank {
        /// Tube calibre 53.3 cm converted to metres.
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub tube_diameter: Quantity<f64>,
        /// Bow torpedo tubes.
        #[sysml::attr(dimensionless, default = 4.0)]
        pub bow_tube_count: f64,
        /// Stern torpedo tube.
        #[sysml::attr(dimensionless, default = 1.0)]
        pub stern_tube_count: f64,
        /// Launch path to the G7a torpedo.
        #[sysml::port]
        pub fire_g7a_out: TorpedoLaunchPort,
        /// Launch path to the G7e torpedo.
        #[sysml::port]
        pub fire_g7e_out: TorpedoLaunchPort,
    }

    /// Abstract torpedo fired from the torpedo tubes.
    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo
    /// Provenance: G7e torpedo › G7e(TII)
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct Torpedo {
        /// Tube loading and launch port.
        #[sysml::port]
        pub tube_in: Conjugated<TorpedoLaunchPort>,
    }

    /// G7a(TI) steam-driven (wet-heater) torpedo.
    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Length prepared for launch (source: 7163 mm).
        #[sysml::attr(unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        /// Diameter 533.4 mm (21 inch).
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Weight prepared for launch with warhead (source: 1538 kg).
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub mass: Quantity<f64>,
        /// Speed at the Weitschuss setting (source: 30 kn, 15.433 m/s; 40 kn and 44 kn are other settings).
        #[sysml::attr(unit = "m/s", default = 15.433)]
        pub speed: Quantity<f64>,
        /// Maximum running distance at 30 kn (source: 12000 m).
        #[sysml::attr(unit = "m", default = 12000.0)]
        pub max_running_distance: Quantity<f64>,
        /// Warhead explosive charge: the source gives a 250–300 kg range, not one value.
        #[sysml::attr(unit = "kg", tbd_value = "source gives a 250-300 kg range depending on warhead type")]
        pub warhead_mass: Quantity<f64>,
        /// Tube launch input inherited from Torpedo.
        #[sysml::port(redefines)]
        pub tube_in: Conjugated<TorpedoLaunchPort>,
    }

    /// G7e electric torpedo (TIII standard from 1942; TIIIa variant range 7500 m).
    /// Provenance: G7e torpedo
    /// Provenance: G7e torpedo › G7e(TIII)
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Length of the G7e (source: about 7.2 m).
        #[sysml::attr(unit = "m", default = 7.2)]
        pub length: Quantity<f64>,
        /// Diameter 533.4 mm (21 inch).
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Speed of the G7e(TIII) (source: 30 kn, 15.433 m/s).
        #[sysml::attr(unit = "m/s", default = 15.433)]
        pub speed: Quantity<f64>,
        /// Range of the G7e(TIII) (source: 5000 m; TIIIa 7500 m).
        #[sysml::attr(unit = "m", default = 5000.0)]
        pub max_running_distance: Quantity<f64>,
        /// Mass is not stated in the retrieved passages.
        #[sysml::attr(unit = "kg", tbd_value = "torpedo mass not stated in the retrieved G7e passages")]
        pub mass: Quantity<f64>,
        /// Warhead charge: the source gives 250-280 kg of Schiesswolle 36, not one value.
        #[sysml::attr(unit = "kg", tbd_value = "source gives a 250-280 kg range of Schiesswolle 36")]
        pub warhead_mass: Quantity<f64>,
        /// Tube launch input inherited from Torpedo.
        #[sysml::port(redefines)]
        pub tube_in: Conjugated<TorpedoLaunchPort>,
    }

    /// 8.8 cm SK C/35 quick-firing deck gun.
    /// Provenance: 8.8 cm SK C/35 naval gun › Description
    /// Provenance: Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Bore calibre 88 mm.
        #[sysml::attr(unit = "m", default = 0.088)]
        pub bore_diameter: Quantity<f64>,
        /// Overall length (source: 3.985 m).
        #[sysml::attr(unit = "m", default = 3.985)]
        pub length: Quantity<f64>,
        /// Gun weight (source: 776 kg).
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub mass: Quantity<f64>,
        /// Muzzle velocity with the HE round (source: 700 m/s).
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
        /// Projectile mass of the HE round (source: 9.5 kg).
        #[sysml::attr(unit = "kg", default = 9.5)]
        pub projectile_mass: Quantity<f64>,
        /// Barrel length in calibres (source: "sometimes described as 45 caliber").
        #[sysml::attr(dimensionless, default = 45.0)]
        pub barrel_calibre_count: f64,
    }
}

/// STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing and wiring
/// the Type VIIC subsystems (reference configuration of U-96 with F46 diesels).
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Type VII submarine context: hull, propulsion, snorkel, torpedo armament and deck gun.
    #[sysml::part]
    #[sysml::connect(
        interface = AirIntakeLink,
        name = "snorkelToDieselAir",
        from = snorkel.air_out,
        to = diesel_engine.air_in
    )]
    #[sysml::connect(
        interface = MechanicalPowerLink,
        name = "dieselToMotor",
        from = diesel_engine.mech_out,
        to = electric_motor.mech_in
    )]
    #[sysml::connect(
        interface = ElectricPowerLink,
        name = "batteryToMotor",
        from = battery.power_out,
        to = electric_motor.power_in
    )]
    #[sysml::connect(
        interface = TorpedoLoadLink,
        name = "tubesToG7a",
        from = torpedo_tubes.fire_g7a_out,
        to = g7a_torpedo.tube_in
    )]
    #[sysml::connect(
        interface = TorpedoLoadLink,
        name = "tubesToG7e",
        from = torpedo_tubes.fire_g7e_out,
        to = g7e_torpedo.tube_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiSubmarine {
        #[sysml::part]
        pub hull: TypeViiCHull,
        #[sysml::part]
        pub diesel_engine: GermaniawerftDieselEngine,
        #[sysml::part]
        pub electric_motor: ElectricMotor,
        #[sysml::part]
        pub battery: Battery,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub torpedo_tubes: TorpedoTubeBank,
        #[sysml::part]
        pub g7a_torpedo: G7aTorpedo,
        #[sysml::part]
        pub g7e_torpedo: G7eTorpedo,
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
    fn snorkel_speed_limit_is_six_knots_in_si() {
        let req = requirements::SnorkelRaisedSpeedLimit::default();
        assert!((req.max_speed_snorkel_raised.value() - 6.0 * 1852.0 / 3600.0).abs() < 1e-3);
    }
}
