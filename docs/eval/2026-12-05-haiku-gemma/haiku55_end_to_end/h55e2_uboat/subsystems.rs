/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`).
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Single-hull pressure hull (outer hull is also the pressure hull).
    #[sysml::part]
    #[sysml::satisfy(req = TypeViiDepthReq, id = "TVII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Source: German submarine U-96 (1940) › Design (line 11): "capable of operating at depths of up to 230 m"
        #[sysml::attr(unit = "m", default = 230.0)]
        pub operating_depth: Quantity<f64>,
    }

    /// Germaniawerft F46 diesel engine (two per boat).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {}

    /// AEG GU 460 double-acting electric motor (two per boat).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::port]
        pub input: Conjugated<ElectricPowerPort>,
    }

    /// Propulsion battery.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        #[sysml::attr(unit = "J", tbd_value = "KB gives no Type VII battery capacity figure")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub out: ElectricPowerPort,
    }

    /// Snorkel (folds forward into a recess on the port side on Type VII).
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedReq, id = "TVII-REQ-002")]
    #[sysml::satisfy(req = SnorkelSpeedAltReq, id = "TVII-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {}

    /// 53.3 cm torpedo tube.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(unit = "m", default = 0.533)]
        pub diameter: Quantity<f64>,
        #[sysml::port]
        pub load: Conjugated<TorpedoLoadPort>,
    }

    /// Abstract torpedo round carried by the boat. Length, warhead and running distance vary by variant.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoRound {
        #[sysml::attr(unit = "m", tbd_value = "varies by variant")]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by variant")]
        pub warhead_charge: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant")]
        pub max_running_distance: Quantity<f64>,
        #[sysml::port]
        pub round: TorpedoLoadPort,
    }

    /// G7a(TI) steam-driven wet-heater torpedo.
    #[sysml::part]
    #[sysml::specializes(TorpedoRound)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(redefines = "length", unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 29): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub mass: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "warhead holding a charge of approximately 280 kg of Schießwolle 36"
        #[sysml::attr(redefines = "warheadCharge", unit = "kg", default = 280.0)]
        pub warhead_charge: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "7,500 m at 74 km/h (8,250 yd at 40 kt)"
        #[sysml::attr(redefines = "maxRunningDistance", unit = "m", default = 7500.0)]
        pub max_running_distance: Quantity<f64>,
    }

    /// G7e electric torpedo (battery-driven, quiet, no wake).
    #[sysml::part]
    #[sysml::specializes(TorpedoRound)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo (line 3): "measured 533.4 mm in diameter and about 7.2 m in length"
        #[sysml::attr(redefines = "length", unit = "m", default = 7.2)]
        pub length: Quantity<f64>,
        #[sysml::attr(redefines = "warheadCharge", unit = "kg", tbd_value = "KB gives range 250-280 kg, no single value")]
        pub warhead_charge: Quantity<f64>,
        #[sysml::attr(redefines = "maxRunningDistance", unit = "m", tbd_value = "range differs by version: 5000 m (TII, TIII) vs 7500 m (TIIIa)")]
        pub max_running_distance: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 deck gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: Type VII submarine › Armament (line 17): "The Type VII mounted an 8.8 cm quick-firing deck gun"
        #[sysml::attr(unit = "m", default = 0.088)]
        pub caliber: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun (line 3): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun (line 3): "The High Explosive (HE) round has a muzzle velocity of 700 m/s."
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
    }

    /// 2 cm C/30 anti-aircraft gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AntiAircraftGun {
        /// Source: Type VII submarine › Armament (line 17): "Type VII U-boats received one 2 cm C/30 anti-aircraft gun"
        #[sysml::attr(unit = "m", default = 0.02)]
        pub caliber: Quantity<f64>,
    }

    /// Diesel-electric propulsion plant: two diesel engines, two electric motors and the battery.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct PropulsionPlant {
        #[sysml::part(mult = "2")]
        pub diesel_engine: [DieselEngine; 2],
        #[sysml::part(mult = "2")]
        pub electric_motor: [ElectricMotor; 2],
        #[sysml::part]
        pub battery: Battery,
    }

    /// Torpedo armament: five tubes, fourteen rounds, and the G7e and G7a torpedo types carried.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoArmament {
        #[sysml::part(mult = "5")]
        pub torpedo_tube: [TorpedoTube; 5],
        #[sysml::part(mult = "14")]
        pub torpedo: [TorpedoRound; 14],
        /// Electric torpedo type carried by the boat (the 14-round count is the TorpedoRound multiplicity above).
        #[sysml::part]
        pub g7e_type: G7eTorpedo,
        /// Steam torpedo type carried by the boat (the 14-round count is the TorpedoRound multiplicity above).
        #[sysml::part]
        pub g7a_type: G7aTorpedo,
    }

    /// Abstract Type VII boat: shared hardware and class-level attributes. Per-boat values are redefined on instances.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub overall_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub pressure_hull_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS" (2800 PS x 735.4988 W/PS)
        #[sysml::attr(unit = "W", default = 2059396.64)]
        pub surfaced_power_total_min: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS" (3200 PS x 735.4988 W/PS)
        #[sysml::attr(unit = "W", default = 2353596.16)]
        pub surfaced_power_total_max: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS" (750 PS x 735.4988 W/PS)
        #[sysml::attr(unit = "W", default = 551624.1)]
        pub submerged_motor_power_total: Quantity<f64>,
        /// Source: Type VII submarine › Design (line 11): "resulted in a very short diving time of 30 seconds"
        #[sysml::attr(unit = "s", default = 30.0)]
        pub dive_time: Quantity<f64>,
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part]
        pub propulsion: PropulsionPlant,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub torpedo_armament: TorpedoArmament,
        #[sysml::part]
        pub deck_gun: DeckGun,
        #[sysml::part]
        pub aa_gun: AntiAircraftGun,
    }

    /// Type VIIB class: hull extended by 2 m, saddle tanks with fuel, stern tube moved inside the pressure hull.
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "the hull was extended by 2 m"
        #[sysml::attr(unit = "m", default = 2.0)]
        pub hull_extension: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "saddle tanks with 40 t of fuel added 2500 nmi of range" (40 t = 40000 kg)
        #[sysml::attr(unit = "kg", default = 40000.0)]
        pub saddle_tank_fuel: Quantity<f64>,
    }

    /// Type VIIC class: pressure-hull thickness before the VIIC/41 strengthening.
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "increasing the thickness of the hull from 18.5 mm to 21 mm"
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub hull_thickness: Quantity<f64>,
    }

    /// U-47, a Type VIIB boat (commissioned 17 December 1938; lost March 1941).
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 13): "U-47 had a displacement of 753 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "857 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 857000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "She had a total length of 66.50 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 66.5)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a pressure hull length of 48.80 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 48.8)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "maximum surface speed of 17.9 kn" (17.9 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.20855)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "a maximum submerged speed of 8 kn" (8 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.11555)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 13): "When submerged, the boat could operate for 90 nmi at 4 kn" (90 nmi x 1852 m)
        #[sysml::attr(redefines = "submergedRange", unit = "m", default = 166680.0)]
        pub submerged_range: Quantity<f64>,
    }

    /// U-96, a Type VIIC boat (commissioned 1940).
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 11): "U-96 had a displacement of 769 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "871 t while submerged"
        #[sysml::attr(redefines = "submergedDisplacement", unit = "kg", default = 871000.0)]
        pub submerged_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "She had a total length of 67.10 m"
        #[sysml::attr(redefines = "overallLength", unit = "m", default = 67.1)]
        pub overall_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "a pressure hull length of 50.50 m"
        #[sysml::attr(redefines = "pressureHullLength", unit = "m", default = 50.5)]
        pub pressure_hull_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "maximum surface speed of 17.7 kn" (17.7 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.10566)]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "maximum submerged speed of 7.6 kn" (7.6 kn x 0.514444 m/s per kn)
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.90977)]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 11): "the boat could operate for 80 nmi at 4 kn" (80 nmi x 1852 m)
        #[sysml::attr(redefines = "submergedRange", unit = "m", default = 148160.0)]
        pub submerged_range: Quantity<f64>,
    }
}
