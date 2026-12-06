/// Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints and the Type VII class hierarchy.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Single-hull pressure hull (outer hull is also the pressure hull).
    #[sysml::part]
    #[sysml::satisfy(req = DepthReq, id = "REQ-DPT-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Type VIIC plate thickness before the VIIC/41 upgrade (21 mm for VIIC/41).
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "By increasing the thickness of the hull from 18.5 mm to 21 mm"
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub plate_thickness: Quantity<f64>,
    }

    /// Diesel engine for surface cruising, air-breathing through the snorkel.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::attr(unit = "W", tbd_value = "sources give 2800 to 3200 PS total for the two engines (Germaniawerft F46); per-engine SI value not pinned")]
        pub rated_power: Quantity<f64>,
        #[sysml::port]
        pub air_in: Conjugated<AirIntakePort>,
    }

    /// Electric motor for submerged propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        /// Set power of the two motors together: 750 PS converted at 1 PS = 735.5 W; the source gives the total for both motors.
        /// Source: German submarine U-47 (1938) › Design (line 11): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS"
        #[sysml::attr(unit = "W", default = 551625.0)]
        pub set_power: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<ElectricPowerPort>,
    }

    /// Storage battery bank feeding the electric motors when submerged.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryBank {
        #[sysml::attr(unit = "J", tbd_value = "no battery capacity stated in the KB; only submerged range and speed are given")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub power_out: ElectricPowerPort,
    }

    /// Snorkel: air intake allowing diesel operation while submerged.
    /// Source: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145): "The Schnorchel nonetheless allowed old Type VII and IX U-boats to operate in waters that were previously denied to them."
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedReq, id = "REQ-SNK-001")]
    #[sysml::satisfy(req = SnorkelOperatingSpeedReq, id = "REQ-SNK-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: AirIntakePort,
    }

    /// 8.8 cm SK C/35 deck gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Projectile diameter 88 mm.
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "fired a 9.5 kg projectile 88 mm in diameter"
        #[sysml::attr(unit = "m", default = 0.088)]
        pub calibre: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "had an overall length of 3.985 m"
        #[sysml::attr(unit = "m", default = 3.985)]
        pub length: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "A 2.82 kg propellent charge produced muzzle velocity of 700 m/s"
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
    }

    /// 53.3 cm torpedo tube.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 21): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(unit = "m", default = 0.533)]
        pub caliber: Quantity<f64>,
    }

    /// Abstract torpedo round carried in the boat (G7a or G7e).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoRound {
        #[sysml::attr(unit = "m", tbd_value = "max running distance varies by torpedo variant (G7e: 5000 m for TII/TIII, 7500 m for TIIIa)")]
        pub max_range: Quantity<f64>,
    }

    /// G7a(TI) steam (wet-heater) torpedo.
    #[sysml::part]
    #[sysml::specializes(TorpedoRound)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Diameter: 533.4 mm"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub mass: Quantity<f64>,
        /// 7500 m is the 40 kn setting; 12000 m at 30 kn and 5000 m at 44 kn are the other settings.
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Max running distance: 12000 m (30 kn) / 7500 m (40 kn) / 5000 m (44 kn)"
        #[sysml::attr(redefines = "maxRange", unit = "m", default = 7500.0)]
        pub max_range: Quantity<f64>,
    }

    /// G7e electric torpedo.
    #[sysml::part]
    #[sysml::specializes(TorpedoRound)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        #[sysml::attr(redefines = "maxRange", unit = "m", tbd_value = "G7e variant not fixed in the KB: TII and TIII 5000 m, TIIIa 7500 m")]
        pub max_range: Quantity<f64>,
    }

    /// Shared Type VII hardware (abstract class): hull, propulsion, armament, boat-level attributes.
    #[sysml::part(abstract)]
    #[sysml::connect(interface = PowerLink, name = "batteryToMotorPort", from = battery.power_out, to = electric_motor[0].power_in)]
    #[sysml::connect(interface = PowerLink, name = "batteryToMotorStarboard", from = battery.power_out, to = electric_motor[1].power_in)]
    #[sysml::connect(interface = AirIntakeLink, name = "snorkelToDieselPort", from = snorkel.air_out, to = diesel_engine[0].air_in)]
    #[sysml::connect(interface = AirIntakeLink, name = "snorkelToDieselStarboard", from = snorkel.air_out, to = diesel_engine[1].air_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboat {
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part(mult = "2")]
        pub diesel_engine: [DieselEngine; 2],
        #[sysml::part(mult = "2")]
        pub electric_motor: [ElectricMotor; 2],
        #[sysml::part]
        pub battery: BatteryBank,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub deck_gun: DeckGun,
        #[sysml::part(mult = "5")]
        pub torpedo_tube: [TorpedoTube; 5],
        /// Fourteen torpedo rounds carried (G7a or G7e, typed by the abstract TorpedoRound).
        #[sysml::part(mult = "14")]
        pub torpedo: [TorpedoRound; 14],
        /// Standard-issue steam torpedo type carried by Type VII boats (type designation only).
        #[sysml::part]
        pub standard_torpedo: G7aTorpedo,
        /// Electric torpedo type carried alongside the G7a (type designation only).
        #[sysml::part]
        pub electric_torpedo: G7eTorpedo,
        #[sysml::attr(unit = "kg", tbd_value = "surface displacement varies by boat; set on each boat instance")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "submerged displacement varies by boat; set on each boat instance")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "overall length varies by boat; set on each boat instance")]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "beam is set on each boat instance")]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "surface speed varies by boat; set on each boat instance")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "submerged speed varies by boat; set on each boat instance")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "class-level depth not stated; the VIIC/41 upgrade raised depth by 20%; boat instances give 230 m")]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "submerged range varies by boat; set on each boat instance")]
        pub submerged_range: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "surface range varies by boat; set on each boat instance")]
        pub surface_range: Quantity<f64>,
        /// Class-level Type VII diving time (the same figure applies to the class, not one boat).
        /// Source: Type VII submarine › Design (line 11): "resulted in a very short diving time of 30 seconds"
        #[sysml::attr(unit = "s", default = 30.0)]
        pub dive_time: Quantity<f64>,
    }

    /// Type VIIB: hull extended for fuel and range; one rudder per propeller.
    #[sysml::part]
    #[sysml::specializes(TypeViiUboat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "the hull was extended by 2 m to increase the internal fuel storage"
        #[sysml::attr(unit = "m", default = 2.0)]
        pub hull_extension: Quantity<f64>,
    }

    /// Type VIIC: sonar frame section added in the control room.
    #[sysml::part]
    #[sysml::specializes(TypeViiUboat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "A full frame section of 0.6 m was added in the control room to provide space for a sonar room"
        #[sysml::attr(unit = "m", default = 0.6)]
        pub sonar_frame_section: Quantity<f64>,
    }

    /// U-47: Type VIIB boat (commissioned 17 December 1938 under Günther Prien; lost March 1941).
    /// Boat-specific service fact: on 14 October 1939 she penetrated Scapa Flow and sank the battleship HMS Royal Oak.
    /// Source: German submarine U-47 (1938) › Service history › Sinking of HMS Royal Oak (line 33): "On 14 October 1939 (six days after leaving port), she succeeded in penetrating the Royal Navy's primary base at Scapa Flow."
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "857 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "She had a total length of 66.50 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 66.5)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// 17.9 kn converted to m/s (1 kn = 0.514444 m/s).
        /// Source: German submarine U-47 (1938) › Design (line 11): "The submarine had a maximum surface speed of 17.9 kn"
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.2085)]
        pub max_surface_speed: Quantity<f64>,
        /// 8 kn converted to m/s (1 kn = 0.514444 m/s).
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn"
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.1156)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        /// 90 nmi converted to m (1 nmi = 1852 m).
        /// Source: German submarine U-47 (1938) › Design (line 11): "When submerged, the boat could operate for 90 nmi at 4 kn"
        #[sysml::attr(redefines = "submergedRange", unit = "m", default = 166680.0)]
        pub submerged_range: Quantity<f64>,
        /// 8700 nmi converted to m (1 nmi = 1852 m).
        /// Source: German submarine U-47 (1938) › Design (line 11): "when surfaced, she could travel 8700 nmi at 10 kn"
        #[sysml::attr(redefines = "surfaceRange", unit = "m", default = 16112400.0)]
        pub surface_range: Quantity<f64>,
    }

    /// U-96: Type VIIC boat (commissioned 1940). Boat-specific fate: sunk by US bombs in the Wilhelmshaven pens on 30 March 1945.
    /// Source: German submarine U-96 (1940) › Service history (line 15): "On 30 March 1945, U-96 was sunk by US bombs while in the submarine pens in Wilhelmshaven."
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "and 871 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 67.1)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// 17.7 kn converted to m/s (1 kn = 0.514444 m/s).
        /// Source: German submarine U-96 (1940) › Design (line 9): "The submarine had a maximum surface speed of 17.7 kn"
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.1057)]
        pub max_surface_speed: Quantity<f64>,
        /// 7.6 kn converted to m/s (1 kn = 0.514444 m/s).
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn"
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.9098)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "The boat was capable of operating at depths of up to 230 m."
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        /// 80 nmi converted to m (1 nmi = 1852 m).
        /// Source: German submarine U-96 (1940) › Design (line 9): "the boat could operate for 80 nmi at 4 kn"
        #[sysml::attr(redefines = "submergedRange", unit = "m", default = 148160.0)]
        pub submerged_range: Quantity<f64>,
        /// 8500 nmi converted to m (1 nmi = 1852 m).
        /// Source: German submarine U-96 (1940) › Design (line 9): "she could travel 8500 nmi at 10 kn"
        #[sysml::attr(redefines = "surfaceRange", unit = "m", default = 15742000.0)]
        pub surface_range: Quantity<f64>,
    }
}
