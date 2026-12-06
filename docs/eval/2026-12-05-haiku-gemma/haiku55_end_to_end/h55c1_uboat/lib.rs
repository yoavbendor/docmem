//! `TypeViiUboat` system model (German Type VII U-boats, focus Type VIIC; Type VIIB variant).
//!
//! Layers: 1 `TypeViiUboatTypes` (items, ports, interfaces), 2 `TypeViiUboatRequirements`,
//! 3 `TypeViiUboatSubsystems` (reusable part defs, Type VII classes, boat instances),
//! 4 `TypeViiUboatContext` (top-level).
//!
//! Gaps in the KB (Wikipedia spec table lost; battery data absent) are `tbd_value` entries, never numbers.
//! Unit conversions: 1 PS = 735.499 W; 1 kn = 1852/3600 m/s; 1 nmi = 1852 m; 1 t = 1000 kg.

use sysml_dsl::prelude::*;

/// Layer 1 (`TypeViiUboatTypes`): payload items, ports and interfaces.
#[sysml::package(name = "TypeViiUboatTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Torpedo payload passed from stowage to tube (53.3 cm class).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoRound {
        /// Source: G7a torpedo (line 3): "Diameter: 533.4 mm (21")"
        #[sysml::attr(default = 0.5334, unit = "m")]
        pub diameter: Quantity<f64>,
    }

    /// Shaft power carried on a mechanical link.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DrivePower {
        /// TBD: no item-level power value in the source; the rated values sit on the engine and motor parts.
        #[sysml::attr(unit = "W", tbd_value = "item-level power not stated; see engine and motor part values")]
        pub rated_power: Quantity<f64>,
    }

    /// Electrical energy carried from batteries to motors.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPower {
        /// TBD: battery / bus voltage is not in the verified KB passages (Wikipedia spec table lost).
        #[sysml::attr(unit = "V", tbd_value = "bus voltage not in KB (Wikipedia Type VII spec table lost)")]
        pub bus_voltage: Quantity<f64>,
    }

    /// Torpedo transfer port (stowage side, out).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct TorpedoPort {
        #[sysml::out_item]
        pub torpedo: TorpedoRound,
    }

    /// Mechanical drive port (out).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct MechanicalPort {
        #[sysml::out_item]
        pub drive: DrivePower,
    }

    /// Electrical power port (out).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPort {
        #[sysml::out_item]
        pub power: ElectricalPower,
    }

    /// Abstract parent for all Type VII interfaces.
    #[sysml::interface(abstract)]
    pub struct TypeViiChannel {}

    /// Torpedo transfer from stowage to tube.
    #[sysml::interface]
    #[sysml::specializes(TypeViiChannel)]
    pub struct TorpedoTransferLink {
        #[sysml::end]
        pub source: TorpedoPort,
        #[sysml::end]
        pub sink: Conjugated<TorpedoPort>,
    }

    /// Mechanical drive link (diesel or motor to propeller shafts).
    #[sysml::interface]
    #[sysml::specializes(TypeViiChannel)]
    pub struct MechanicalPowerLink {
        #[sysml::end]
        pub source: MechanicalPort,
        #[sysml::end]
        pub sink: Conjugated<MechanicalPort>,
    }

    /// Electrical link (battery to motors).
    #[sysml::interface]
    #[sysml::specializes(TypeViiChannel)]
    pub struct ElectricalPowerLink {
        #[sysml::end]
        pub source: ElectricalPort,
        #[sysml::end]
        pub sink: Conjugated<ElectricalPort>,
    }
}

/// Layer 2 (`TypeViiUboatRequirements`): requirements stated in the KB, with provenance.
#[sysml::package(name = "TypeViiUboatRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Submarines with snorkels raised shall not exceed six knots.
    #[sysml::requirement(id = "VII-REQ-001")]
    #[sysml::rationale("Source: Submarine snorkel › Operational limitations (line 25): U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.")]
    #[sysml::require_constraint(measured_snorkel_speed <= max_snorkel_speed)]
    #[derive(Debug, Clone, Copy)]
    pub struct SnorkelSpeedRequirement {
        /// Source: Submarine snorkel › Operational limitations (line 25): "limited to six knots" (6 kn = 3.0867 m/s)
        #[sysml::attr(default = 3.0867, unit = "m/s")]
        pub max_snorkel_speed: Quantity<f64>,
        /// EVIDENCE: measured by a test / verification case, no default.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_snorkel_speed: Quantity<f64>,
    }

    /// The boat shall be capable of operating at depths of up to 230 m.
    #[sysml::requirement(id = "VII-REQ-002")]
    #[sysml::rationale("Source: German submarine U-96 (1940) › Design (line 9): The submarine was capable of operating at depths of up to 230 m.")]
    #[sysml::require_constraint(measured_operating_depth >= required_operating_depth)]
    #[derive(Debug, Clone, Copy)]
    pub struct OperatingDepthRequirement {
        /// Source: German submarine U-96 (1940) › Design (line 9): "capable of operating at depths of up to 230 m"
        #[sysml::attr(default = 230.0, unit = "m")]
        pub required_operating_depth: Quantity<f64>,
        /// EVIDENCE: measured by a test / verification case, no default.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_operating_depth: Quantity<f64>,
    }
}

/// Layer 3 (`TypeViiUboatSubsystems`): reusable hardware part defs, Type VII classes, and boat instances.
#[sysml::package(name = "TypeViiUboatSubsystems")]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Type VII submarine › Design
    #[sysml::part]
    #[sysml::satisfy(req = OperatingDepthRequirement, id = "VII-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Source: Type VII submarine (line 3): "very short diving time of 30 seconds"
        #[sysml::attr(default = 30.0, unit = "s")]
        pub diving_time: Quantity<f64>,
    }

    /// Provenance: German submarine U-96 (1940) › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngineSet {
        /// Source: German submarine U-96 (1940) › Design (line 9): "two Germaniawerft F46 four-stroke, six-cylinder supercharged diesel engines"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub engine_count: f64,
        /// Source: German submarine U-96 (1940) › Design (line 9): "producing a total of 2800 to 3200 PS" (3200 PS = 2.354 MW)
        #[sysml::attr(default = 2354000.0, unit = "W")]
        pub total_engine_power: Quantity<f64>,
        #[sysml::port]
        pub drive_out: MechanicalPort,
    }

    /// Provenance: German submarine U-96 (1940) › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotorSet {
        /// Source: German submarine U-96 (1940) › Design (line 9): "two AEG GU 460/8–27 double-acting electric motors"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub motor_count: f64,
        /// Source: German submarine U-96 (1940) › Design (line 9): "producing a total of 750 PS" (750 PS = 551.6 kW)
        #[sysml::attr(default = 551624.0, unit = "W")]
        pub total_motor_power: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<ElectricalPort>,
        #[sysml::port]
        pub drive_out: MechanicalPort,
    }

    /// Provenance: Type VII submarine › Design (battery data not in verified KB passages)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryBank {
        /// TBD: battery voltage not stated in verified KB passages (Wikipedia spec table lost).
        #[sysml::attr(unit = "V", tbd_value = "battery voltage not in KB (Wikipedia Type VII spec table lost)")]
        pub battery_voltage: Quantity<f64>,
        #[sysml::port]
        pub power_out: ElectricalPort,
    }

    /// Provenance: German submarine U-96 (1940) › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct PropulsionShafts {
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had two shafts and two 1.23 m propellers."
        #[sysml::attr(default = 2.0, dimensionless)]
        pub shaft_count: f64,
        /// Source: German submarine U-96 (1940) › Design (line 9): "two 1.23 m propellers"
        #[sysml::attr(default = 1.23, unit = "m")]
        pub propeller_diameter: Quantity<f64>,
        #[sysml::port]
        pub drive_in: Conjugated<MechanicalPort>,
    }

    /// Provenance: Submarine snorkel › Operational limitations
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedRequirement, id = "VII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {}

    /// Provenance: Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTubeSet {
        /// Source: Type VII submarine (line 3): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(default = 5.0, dimensionless)]
        pub tube_count: f64,
        /// Source: Type VII submarine (line 3): "53.3 cm torpedo tubes"
        #[sysml::attr(default = 0.533, unit = "m")]
        pub tube_caliber: Quantity<f64>,
        #[sysml::port]
        pub torpedo_in: Conjugated<TorpedoPort>,
    }

    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo (line 3): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(default = 7.163, unit = "m")]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(default = 1538.0, unit = "kg")]
        pub weight: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Speed: 30 kn / 40 kn / 44 kn" (44 kn = 22.64 m/s)
        #[sysml::attr(default = 22.64, unit = "m/s")]
        pub max_speed: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "12000 m (30 kn)" max running distance at 30 kn (7500 m at 40 kn)
        #[sysml::attr(default = 12000.0, unit = "m")]
        pub max_running_distance: Quantity<f64>,
    }

    /// Provenance: G7e torpedo › G7e(TIII)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo › G7e(TIII) (line 21): "Range for the TIII was the same as the TII, at 5000 m."
        #[sysml::attr(default = 5000.0, unit = "m")]
        pub max_running_distance: Quantity<f64>,
        /// Source: G7e torpedo › G7e(TIII) (line 21): "The TIIIa ... could achieve 30 kn" (30 kn = 15.43 m/s)
        #[sysml::attr(default = 15.43, unit = "m/s")]
        pub max_speed: Quantity<f64>,
    }

    /// Provenance: Type VII submarine › Design / Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoStowage {
        #[sysml::part]
        pub g7a: G7aTorpedo,
        #[sysml::part]
        pub g7e: G7eTorpedo,
        #[sysml::port]
        pub torpedo_out: TorpedoPort,
    }

    /// Provenance: Type VII submarine › Armament
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: Type VII submarine (line 3): "The Type VII mounted an 8.8 cm quick-firing deck gun." (removed from end of 1942; not modeled as a state)
        #[sysml::attr(default = 1.0, dimensionless)]
        pub gun_count: f64,
        /// Source: German submarine U-96 (1940) › Design (line 9): "one 8.8 cm SK C/35 naval gun, 220 rounds"
        #[sysml::attr(default = 0.088, unit = "m")]
        pub caliber: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "220 rounds"
        #[sysml::attr(default = 220.0, dimensionless)]
        pub ammunition_round_count: f64,
    }

    /// Shared Type VII hardware: abstract class composing the hardware usages, their connections,
    /// and the per-boat attributes (values differ by boat, so each boat redefines them).
    /// Provenance: Type VII submarine › Design
    #[sysml::part(abstract)]
    #[sysml::connect(interface = ElectricalPowerLink, name = "batteryToMotors", from = batteries.power_out, to = motors.power_in)]
    #[sysml::connect(interface = MechanicalPowerLink, name = "dieselToShafts", from = diesels.drive_out, to = shafts.drive_in)]
    #[sysml::connect(interface = MechanicalPowerLink, name = "motorsToShafts", from = motors.drive_out, to = shafts.drive_in)]
    #[sysml::connect(interface = TorpedoTransferLink, name = "stowageToTubes", from = stowage.torpedo_out, to = tubes.torpedo_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part]
        pub diesels: DieselEngineSet,
        #[sysml::part]
        pub motors: ElectricMotorSet,
        #[sysml::part]
        pub batteries: BatteryBank,
        #[sysml::part]
        pub shafts: PropulsionShafts,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub tubes: TorpedoTubeSet,
        #[sysml::part]
        pub stowage: TorpedoStowage,
        #[sysml::part]
        pub deck_gun: DeckGun,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat; see boat instance")]
        pub surface_displacement: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat; see boat instance")]
        pub submerged_displacement: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub overall_length: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub pressure_hull_length: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub beam: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub height: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub draught: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; see boat instance")]
        pub max_surface_speed: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; see boat instance")]
        pub max_submerged_speed: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub max_operating_depth: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub submerged_range: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see boat instance")]
        pub surface_range: Quantity<f64>,
        /// Varies by boat: each boat instance redefines with its own value.
        #[sysml::attr(tbd_value = "varies by boat; see boat instance", dimensionless)]
        pub torpedo_load_count: f64,
    }

    /// Type VIIB class: extended hull with saddle tanks.
    /// Provenance: Type VII submarine › Subclasses › Type VIIB
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "saddle tanks with 40 t of fuel"
        #[sysml::attr(default = 40000.0, unit = "kg")]
        pub saddle_tank_fuel_mass: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "the hull was extended by 2 m"
        #[sysml::attr(default = 2.0, unit = "m")]
        pub hull_extension_length: Quantity<f64>,
    }

    /// Type VIIC class: sonar-room frame insert.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "A full frame section of 0.6 m was added in the control room"
        #[sysml::attr(default = 0.6, unit = "m")]
        pub sonar_room_frame_length: Quantity<f64>,
    }

    /// Boat instance: German submarine U-47 (Type VIIB).
    /// Provenance: German submarine U-47 (1938) › Design
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) (line 3): "U-47 had a displacement of 753 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", default = 753000.0, unit = "kg")]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "857 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", default = 857000.0, unit = "kg")]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "a total length of 66.50 m"
        #[sysml::attr(redefines = "overallLength", default = 66.5, unit = "m")]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "a pressure hull length of 48.80 m"
        #[sysml::attr(redefines = "pressureHullLength", default = 48.8, unit = "m")]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", default = 6.2, unit = "m")]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "a height of 9.50 m"
        #[sysml::attr(redefines = "height", default = 9.5, unit = "m")]
        pub height: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "a draught of 4.74 m"
        #[sysml::attr(redefines = "draught", default = 4.74, unit = "m")]
        pub draught: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "maximum surface speed of 17.9 kn" (= 9.21 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", default = 9.21, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "maximum submerged speed of 8 kn" (= 4.12 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", default = 4.12, unit = "m/s")]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "capable of operating at depths of up to 230 m"
        #[sysml::attr(redefines = "maxOperatingDepth", default = 230.0, unit = "m")]
        pub max_operating_depth: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "90 nmi at 4 kn" (90 nmi = 166680 m)
        #[sysml::attr(redefines = "submergedRange", default = 166680.0, unit = "m")]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "8700 nmi at 10 kn" (8700 nmi = 16112400 m)
        #[sysml::attr(redefines = "surfaceRange", default = 16112400.0, unit = "m")]
        pub surface_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) (line 3): "fourteen torpedoes"
        #[sysml::attr(redefines = "torpedoLoadCount", default = 14.0, dimensionless)]
        pub torpedo_load_count: f64,
    }

    /// Boat instance: German submarine U-96 (Type VIIC).
    /// Provenance: German submarine U-96 (1940) › Design
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", default = 769000.0, unit = "kg")]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", default = 871000.0, unit = "kg")]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a total length of 67.10 m"
        #[sysml::attr(redefines = "overallLength", default = 67.1, unit = "m")]
        pub overall_length: Quantity<f64>,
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
        /// Source: German submarine U-96 (1940) › Design (line 9): "maximum surface speed of 17.7 kn" (= 9.11 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", default = 9.11, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "maximum submerged speed of 7.6 kn" (= 3.91 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", default = 3.91, unit = "m/s")]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "capable of operating at depths of up to 230 m"
        #[sysml::attr(redefines = "maxOperatingDepth", default = 230.0, unit = "m")]
        pub max_operating_depth: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "80 nmi at 4 kn" (80 nmi = 148160 m)
        #[sysml::attr(redefines = "submergedRange", default = 148160.0, unit = "m")]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "8500 nmi at 10 kn" (8500 nmi = 15742000 m)
        #[sysml::attr(redefines = "surfaceRange", default = 15742000.0, unit = "m")]
        pub surface_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "fourteen torpedoes"
        #[sysml::attr(redefines = "torpedoLoadCount", default = 14.0, dimensionless)]
        pub torpedo_load_count: f64,
    }
}

/// Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boat instances.
#[sysml::package(name = "TypeViiUboatContext")]
#[sysml::import("TypeViiUboatSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level context: Type VII boat instances U-47 (VIIB) and U-96 (VIIC).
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
    fn requirements_are_satisfied_by_realizing_parts() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("VII-REQ-001"));
        assert!(sysml.contains("VII-REQ-002"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn open_gaps_are_tbds_not_numbers() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "battery / bus voltage gaps must be listed as TBD");
    }
}
