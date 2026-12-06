/// Layer 3 — `TypeViiUboatSubsystems`: Type VII part definitions and boat instances.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Pressure hull: in the Type VII the outer hull is also the pressure hull.
    #[sysml::part]
    #[sysml::satisfy(req = DivingDepthReq, id = "DEP-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Wall thickness is variant-specific: the Type VIIC/41 raised the hull thickness from 18.5 mm to 21 mm, and the sources give no single class value.
        #[sysml::attr(unit = "m", tbd_value = "varies by variant: Type VIIC/41 raised the hull from 18.5 mm to 21 mm; no single class value stated")]
        pub wall_thickness: Quantity<f64>,
    }

    /// Diesel engine for surface propulsion and battery charging.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::port]
        pub shaft_out: ShaftPowerPort,
        #[sysml::port]
        pub air_in: Conjugated<IntakeAirPort>,
    }

    /// Electric motor for submerged propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::port]
        pub shaft_out: ShaftPowerPort,
        #[sysml::port]
        pub power_in: Conjugated<ElectricPowerPort>,
    }

    /// Battery bank supplying the electric motors while submerged.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryBank {
        #[sysml::attr(unit = "J", tbd_value = "battery capacity is not stated in the verified sources (the KB lost the spec table)")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub power_out: ElectricPowerPort,
    }

    /// Propeller shaft driven by the diesel engine or the electric motor.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct PropellerShaft {
        /// Source: German submarine U-47 (1938) › Design (line 11): "She had two shafts and two 1.23 m propellers."
        #[sysml::attr(unit = "m", default = 1.23)]
        pub propeller_diameter: Quantity<f64>,
        #[sysml::port]
        pub diesel_in: Conjugated<ShaftPowerPort>,
        #[sysml::port]
        pub motor_in: Conjugated<ShaftPowerPort>,
    }

    /// Snorkel: lets the diesel engines run while the boat is submerged at periscope depth.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedReq, id = "SNK-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: IntakeAirPort,
    }

    /// Bow or stern torpedo tube.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 21): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes." (53.3 cm = 0.533 m)
        #[sysml::attr(unit = "m", default = 0.533)]
        pub bore_diameter: Quantity<f64>,
        #[sysml::port]
        pub torpedo_in: Conjugated<TorpedoPort>,
    }

    /// Torpedo stowage compartments and external spare canisters.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoStowage {
        #[sysml::port]
        pub torpedo_out: TorpedoPort,
        #[sysml::part]
        pub g7a_torpedo: G7aTorpedo,
        #[sysml::part]
        pub g7e_torpedo: G7eTorpedo,
    }

    /// Abstract torpedo definition shared by the G7a and G7e.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoType {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Diameter: 533.4 mm" (the G7e is also stated as 533.4 mm in diameter in G7e torpedo (line 3))
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "length differs per torpedo type; see the G7a and G7e definitions")]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "mass differs per torpedo type; the G7e mass is not stated in the verified sources")]
        pub mass: Quantity<f64>,
    }

    /// G7a (TI) steam-powered (wet-heater) torpedo.
    #[sysml::part]
    #[sysml::specializes(TorpedoType)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(redefines = "length", unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(redefines = "mass", unit = "kg", default = 1538.0)]
        pub mass: Quantity<f64>,
    }

    /// G7e electric torpedo.
    #[sysml::part]
    #[sysml::specializes(TorpedoType)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length."
        #[sysml::attr(redefines = "length", unit = "m", default = 7.2)]
        pub length: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 quick-firing deck gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: Type VII submarine › Armament (line 21): "The Type VII mounted an 8.8 cm quick-firing deck gun." (8.8 cm = 0.088 m)
        #[sysml::attr(unit = "m", default = 0.088)]
        pub caliber: Quantity<f64>,
    }

    /// Abstract Type VII hull and machinery shared by Type VIIB and Type VIIC.
    #[sysml::part(abstract)]
    #[sysml::connect(interface = ShaftPowerLink, name = "dieselToShaft", from = diesel_engines[0].shaft_out, to = propeller_shafts[0].diesel_in)]
    #[sysml::connect(interface = ShaftPowerLink, name = "motorToShaft", from = electric_motors[0].shaft_out, to = propeller_shafts[0].motor_in)]
    #[sysml::connect(interface = ElectricPowerLink, name = "batteryToMotor", from = battery_bank.power_out, to = electric_motors[0].power_in)]
    #[sysml::connect(interface = IntakeAirLink, name = "snorkelToDiesel", from = snorkel.air_out, to = diesel_engines[0].air_in)]
    #[sysml::connect(interface = TorpedoLoadLink, name = "stowageToTube", from = torpedo_stowage.torpedo_out, to = torpedo_tubes[0].torpedo_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see the U-47 and U-96 instances")]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see the U-47 and U-96 instances")]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m" (the U-96 article gives the same beam)
        #[sysml::attr(unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; see the U-47 and U-96 instances")]
        pub height: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a draught of 4.74 m" (the U-96 article gives the same draught)
        #[sysml::attr(unit = "m", default = 4.74)]
        pub draught: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat; see the U-47 and U-96 instances")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat; see the U-47 and U-96 instances")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; see the U-47 and U-96 instances")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; see the U-47 and U-96 instances")]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m." (the U-96 article gives the same 230 m)
        #[sysml::attr(unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::attr(unit = "W", tbd_value = "sources give a range of 2800 to 3200 PS total for the two diesels, not a single value")]
        pub surface_power: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS for use while submerged" (750 PS = 551624 W, 1 PS = 735.49875 W)
        #[sysml::attr(unit = "W", default = 551624.0)]
        pub submerged_power: Quantity<f64>,
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part(mult = "2")]
        pub diesel_engines: [DieselEngine; 2],
        #[sysml::part(mult = "2")]
        pub electric_motors: [ElectricMotor; 2],
        #[sysml::part]
        pub battery_bank: BatteryBank,
        #[sysml::part(mult = "2")]
        pub propeller_shafts: [PropellerShaft; 2],
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part(mult = "5")]
        pub torpedo_tubes: [TorpedoTube; 5],
        #[sysml::part]
        pub torpedo_stowage: TorpedoStowage,
        #[sysml::part]
        pub deck_gun: DeckGun,
    }

    /// Type VIIB: hull extended for fuel; saddle tanks carry fuel and are the variant's main range change.
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "the hull was extended by 2 m to increase the internal fuel storage"
        #[sysml::attr(unit = "m", default = 2.0)]
        pub hull_extension: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "saddle tanks with 40 t of fuel added 2500 nmi of range at 10 kn" (40 t = 40000 kg)
        #[sysml::attr(unit = "kg", default = 40000.0)]
        pub saddle_tank_fuel_mass: Quantity<f64>,
    }

    /// Type VIIC: sonar-ready frame section added in the control room (the sonar itself was never installed).
    #[sysml::part]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "A full frame section of 0.6 m was added in the control room to provide space for a sonar room"
        #[sysml::attr(unit = "m", default = 0.6)]
        pub sonar_frame_section: Quantity<f64>,
    }

    /// U-47: Type VIIB boat. Provenance: German submarine U-47 (1938) (line 3): "went into service on 17 December 1938 under the command of Günther Prien."
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "a total length of 66.50 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 66.5)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a pressure hull length of 48.80 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 48.8)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a height of 9.50 m"
        #[sysml::attr(redefines = "height", unit = "m", default = 9.5)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface" (753 t = 753000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "and 857 t while submerged" (857 t = 857000 kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum surface speed of 17.9 kn" (17.9 kn = 9.209 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.209)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (8 kn = 4.116 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.116)]
        pub max_submerged_speed: Quantity<f64>,
    }

    /// U-96: Type VIIC boat. Provenance: German submarine U-96 (1940) (line 3): "She was commissioned on 14 September 1940, with Kapitänleutnant Heinrich Lehmann-Willenbrock in command."
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "a total length of 67.10 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 67.1)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 50.5)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a height of 9.60 m"
        #[sysml::attr(redefines = "height", unit = "m", default = 9.6)]
        pub height: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface" (769 t = 769000 kg)
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "and 871 t while submerged" (871 t = 871000 kg)
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum surface speed of 17.7 kn" (17.7 kn = 9.106 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.106)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (7.6 kn = 3.910 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.910)]
        pub max_submerged_speed: Quantity<f64>,
    }
}
