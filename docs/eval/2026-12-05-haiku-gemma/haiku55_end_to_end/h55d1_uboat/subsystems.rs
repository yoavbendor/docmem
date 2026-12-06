/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`),
/// typed by layer-1 ports and satisfying layer-2 requirements.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Single-hull pressure hull (outer hull is the pressure hull).
    /// Provenance: Type VII submarine › Design (line 11)
    #[sysml::part]
    #[sysml::satisfy(req = OperatingDepthReq, id = "TVII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "increasing the thickness of the hull from 18.5 mm to 21 mm" (baseline 18.5 mm)
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub plate_thickness: Quantity<f64>,
    }

    /// Diesel engine set used for surfaced propulsion and battery charging.
    /// Provenance: German submarine U-47 (1938) › Design (line 11)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::attr(unit = "W", tbd_value = "KB gives only a combined range of 2800 to 3200 PS for the two engines, no single rating")]
        pub combined_power: Quantity<f64>,
        #[sysml::port]
        pub air_in: Conjugated<SnorkelAirPort>,
    }

    /// Electric motor set used for submerged propulsion.
    /// Provenance: German submarine U-47 (1938) › Design (line 11)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        /// Source: German submarine U-47 (1938) › Design (line 11): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS for use while submerged" (750 PS x 735.499 W/PS)
        #[sysml::attr(unit = "W", default = 551624.0)]
        pub combined_power: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<ElectricalPowerPort>,
    }

    /// Battery bank that drives the electric motors.
    /// Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout (line 123)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        #[sysml::attr(unit = "J", tbd_value = "battery capacity is not stated in any KB passage")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub power_out: ElectricalPowerPort,
    }

    /// Snorkel that lets the diesels run while the boat is at periscope depth.
    /// Provenance: Submarine snorkel › Operational limitations (line 25)
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedReq, id = "TVII-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        #[sysml::port]
        pub air_out: SnorkelAirPort,
    }

    /// Bow or stern torpedo tube.
    /// Provenance: Type VII submarine › Armament (line 21)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 21): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(unit = "m", default = 0.533)]
        pub caliber: Quantity<f64>,
    }

    /// Abstract torpedo carried by the boat.
    /// Provenance: G7e torpedo (line 3)
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct Torpedo {
        /// Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by variant")]
        pub speed: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant")]
        pub max_range: Quantity<f64>,
    }

    /// G7a(TI) steam torpedo.
    /// Provenance: G7a torpedo › Technical data for G7a(TI) torpedo (line 97)
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub weight: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Speed: 30 kn" (30 kn = 15.4333 m/s)
        #[sysml::attr(redefines = "speed", unit = "m/s", default = 15.4333)]
        pub speed: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Max running distance: 12000 m (30 kn)"
        #[sysml::attr(redefines = "maxRange", unit = "m", default = 12000.0)]
        pub max_range: Quantity<f64>,
    }

    /// G7e electric torpedo (TIII variant as described in the KB).
    /// Provenance: G7e torpedo › G7e(TIII) (line 21)
    #[sysml::part]
    #[sysml::specializes(Torpedo)]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo › G7e(TIII) (line 21): "The TIIIa had a range of 7500 m and could achieve 30 kn." (30 kn = 15.4333 m/s)
        #[sysml::attr(redefines = "speed", unit = "m/s", default = 15.4333)]
        pub speed: Quantity<f64>,
        /// Source: G7e torpedo › G7e(TIII) (line 21): "The TIIIa had a range of 7500 m and could achieve 30 kn."
        #[sysml::attr(redefines = "maxRange", unit = "m", default = 7500.0)]
        pub max_range: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 deck gun.
    /// Provenance: 8.8 cm SK C/35 naval gun › Description (line 7)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The gun fired a 9.5 kg projectile 88 mm in diameter"
        #[sysml::attr(unit = "m", default = 0.088)]
        pub caliber: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub gun_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "produced muzzle velocity of 700 m/s"
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
    }

    /// Abstract Type VII U-boat class: hardware and shared figures for every boat.
    /// Provenance: Type VII submarine › Design (line 11)
    #[sysml::part(abstract)]
    #[sysml::connect(interface = ElectricalPowerLink, name = "batteryToMotor", from = battery.power_out, to = motor.power_in)]
    #[sysml::connect(interface = SnorkelAirLink, name = "snorkelToDiesel", from = snorkel.air_out, to = diesel.air_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiUboat {
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat")]
        pub total_length: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat")]
        pub max_surface_speed: Quantity<f64>,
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
        #[sysml::part(mult = "4")]
        pub bow_tubes: [TorpedoTube; 4],
        #[sysml::part]
        pub stern_tube: TorpedoTube,
        /// Torpedo types carried by the boat. The KB gives fourteen torpedoes in total with no per-type split
        /// (German submarine U-47 (1938) › Design (line 11): "fourteen torpedoes"), so no count is modeled per type.
        #[sysml::part]
        pub g7a_torpedo: G7aTorpedo,
        #[sysml::part]
        pub g7e_torpedo: G7eTorpedo,
        #[sysml::part]
        pub deck_gun: DeckGun,
    }

    /// Type VIIB class.
    /// Provenance: Type VII submarine › Subclasses › Type VIIB (line 43)
    #[sysml::part]
    #[sysml::specializes(TypeViiUboat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 43): "standard displacement rose only from 500 t to 517 t"
        #[sysml::attr(unit = "kg", default = 517000.0)]
        pub standard_displacement: Quantity<f64>,
    }

    /// Type VIIC class.
    /// Provenance: Type VII submarine › Subclasses › Type VIIC (line 47)
    #[sysml::part]
    #[sysml::specializes(TypeViiUboat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "A full frame section of 0.6 m was added in the control room"
        #[sysml::attr(unit = "m", default = 0.6)]
        pub added_frame_length: Quantity<f64>,
    }

    /// U-47, a Type VIIB boat.
    /// Provenance: German submarine U-47 (1938) (line 3)
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "She had a total length of 66.50 m"
        #[sysml::attr(redefines = "totalLength", unit = "m", default = 66.5)]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "The submarine had a maximum surface speed of 17.9 kn" (17.9 kn = 9.2086 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.2086)]
        pub max_surface_speed: Quantity<f64>,
    }

    /// U-96, a Type VIIC boat.
    /// Provenance: German submarine U-96 (1940) (line 3)
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m"
        #[sysml::attr(redefines = "totalLength", unit = "m", default = 67.1)]
        pub total_length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "The submarine had a maximum surface speed of 17.7 kn" (17.7 kn = 9.1057 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.1057)]
        pub max_surface_speed: Quantity<f64>,
    }
}
