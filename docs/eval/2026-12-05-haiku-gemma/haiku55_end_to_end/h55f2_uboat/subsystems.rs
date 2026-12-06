/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`),
/// typed by layer-1 ports and satisfying layer-2 requirements.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Shared Type VII class (abstract): hardware composed once, inherited by every variant and boat.
    /// Per-boat values are not given in the class; each instance redefines them.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat; set on each boat instance")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat; set on each boat instance")]
        pub submerged_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; set on each boat instance")]
        pub total_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; set on each boat instance")]
        pub pressure_hull_length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; set on each boat instance")]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; set on each boat instance")]
        pub height: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; set on each boat instance")]
        pub draught: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; set on each boat instance")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; set on each boat instance")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; set on each boat instance")]
        pub surface_range: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; set on each boat instance")]
        pub submerged_range: Quantity<f64>,
        #[sysml::attr(dimensionless, tbd_value = "varies by boat; set on each boat instance")]
        pub torpedo_load: f64,
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part]
        pub plant: DieselElectricPlant,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part]
        pub armament: TorpedoArmament,
        #[sysml::part]
        pub deck_gun: DeckGun,
    }

    /// Type VIIB variant (abstract): larger saddle-tank fuel and a 2 m longer hull.
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBBoat {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "the hull was extended by 2 m to increase the internal fuel storage"
        #[sysml::attr(unit = "m", default = 2.0)]
        pub hull_extension: Quantity<f64>,
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 39): "saddle tanks with 40 t of fuel added 2500 nmi of range at 10 kn"
        #[sysml::attr(unit = "kg", default = 40000.0)]
        pub saddle_tank_fuel: Quantity<f64>,
    }

    /// Type VIIC variant (abstract): pressure-hull plate thickness.
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiCBoat {
        /// Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "increasing the thickness of the hull from 18.5 mm to 21 mm"
        #[sysml::attr(unit = "m", default = 0.0185)]
        pub pressure_hull_thickness: Quantity<f64>,
    }

    /// Pressure hull: single-hull design, dive time and operating depth.
    #[sysml::part]
    #[sysml::satisfy(req = OperatingDepthReq, id = "TYPEVII-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        /// Source: Type VII submarine › Design (line 11): "resulted in a very short diving time of 30 seconds"
        #[sysml::attr(unit = "s", default = 30.0)]
        pub dive_time: Quantity<f64>,
    }

    /// Diesel-electric propulsion plant: diesels, electric motors and batteries.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselElectricPlant {
        /// Source: German submarine U-96 (1940) › Design (line 9): "producing a total of 750 PS for use while submerged" (750 PS = 551624 W, 1 PS = 735.49875 W)
        #[sysml::attr(unit = "W", default = 551624.0)]
        pub submerged_power_total: Quantity<f64>,
        #[sysml::part(mult = "2")]
        pub diesel: [DieselEngine; 2],
        #[sysml::part(mult = "2")]
        pub motor: [ElectricMotor; 2],
        #[sysml::part]
        pub battery: BatteryBank,
    }

    /// Diesel engine for surface propulsion and battery charging (rating in the sources is a plant total, so none is set per engine).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Electric motor for submerged propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
    }

    /// Battery bank for submerged operation.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryBank {
        #[sysml::attr(unit = "J", tbd_value = "battery capacity is not stated in the sources")]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Snorkel: lets the diesels run while the boat is near the surface.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedLimitReq, id = "TYPEVII-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {
        /// Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots" (6 kn = 3.0867 m/s)
        #[sysml::attr(unit = "m/s", default = 3.0867)]
        pub raised_speed_limit: Quantity<f64>,
        /// Source: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145): "Speed was limited to 8 kn, lest the device snap from stress." (8 kn = 4.1156 m/s; conflicts with the 6 kn figure above, kept for review)
        #[sysml::attr(unit = "m/s", default = 4.1156)]
        pub conflicting_speed_limit: Quantity<f64>,
    }

    /// Torpedo tube (bow or stern).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 21): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(unit = "m", default = 0.533)]
        pub diameter: Quantity<f64>,
    }

    /// G7a (TI) wet-heater torpedo.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Diameter: 533.4 mm"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Weight (prepared for launch with warhead): 1538 kg"
        #[sysml::attr(unit = "kg", default = 1538.0)]
        pub weight: Quantity<f64>,
        /// Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Max running distance: 12000 m (30 kn)"
        #[sysml::attr(unit = "m", default = 12000.0)]
        pub max_range: Quantity<f64>,
    }

    /// G7e (TIII) electric torpedo.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo › G7e(TIII) (line 21): "The TIIIa had a range of 7500 m and could achieve 30 kn."
        #[sysml::attr(unit = "m", default = 7500.0)]
        pub max_range: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "the standard G7e(TIII) weight is not stated; the sources give only variant weights")]
        pub weight: Quantity<f64>,
    }

    /// Torpedo armament: bow and stern tubes plus the torpedo types carried in service (not counts).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoArmament {
        #[sysml::part(mult = "4")]
        pub bow_tube: [TorpedoTube; 4],
        #[sysml::part]
        pub stern_tube: TorpedoTube,
        #[sysml::part]
        pub g7a: G7aTorpedo,
        #[sysml::part]
        pub g7e: G7eTorpedo,
    }

    /// 8.8 cm deck gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun {
        /// Source: Type VII submarine › Armament (line 21): "The Type VII mounted an 8.8 cm quick-firing deck gun."
        #[sysml::attr(unit = "m", default = 0.088)]
        pub calibre: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › History › Naval guns (line 25): "with a nominal ammunition allowance of 220 rounds"
        #[sysml::attr(dimensionless, default = 220.0)]
        pub ammunition: f64,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub gun_mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "produced muzzle velocity of 700 m/s"
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
    }

    /// Type VIIB boat U-47 (1938): instance of the VIIB variant.
    /// Provenance: German submarine U-47 (1938) › Service history › Sinking of HMS Royal Oak (line 33): on 14 October 1939 U-47 penetrated Scapa Flow and sank the battleship HMS Royal Oak with torpedoes.
    /// Provenance: German submarine U-47 (1938) (line 3): laid down 25 February 1937 at Friedrich Krupp Germaniawerft (yard number 582); in service 17 December 1938 under Günther Prien; disappeared March 1941.
    #[sysml::part]
    #[sysml::specializes(TypeViiBBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface and 857 t while submerged."
        #[sysml::attr(redefines = "surfaceDisplacement", default = 753000.0, unit = "kg")]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface and 857 t while submerged."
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
        /// Source: German submarine U-47 (1938) › Design (line 11): "maximum surface speed of 17.9 kn" (17.9 kn = 9.2086 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", default = 9.2086, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (8 kn = 4.1156 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", default = 4.1156, unit = "m/s")]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "when surfaced, she could travel 8700 nmi at 10 kn" (8700 nmi = 16112400 m)
        #[sysml::attr(redefines = "surfaceRange", default = 16112400.0, unit = "m")]
        pub surface_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "the boat could operate for 90 nmi at 4 kn" (90 nmi = 166680 m)
        #[sysml::attr(redefines = "submergedRange", default = 166680.0, unit = "m")]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "fourteen torpedoes"
        #[sysml::attr(redefines = "torpedoLoad", default = 14.0, dimensionless)]
        pub torpedo_load: f64,
    }

    /// Type VIIC boat U-96 (1940): instance of the VIIC variant.
    /// Provenance: German submarine U-96 (1940) › Service history › After active service (line 115): "When US Eighth Air Force attacked Wilhelmshaven on 30 March 1945, U-96 was sunk in Hipper basin."
    /// Provenance: German submarine U-96 (1940) (line 3): keel laid 16 September 1939 at Germaniawerft (yard number 601); commissioned 14 September 1940 under Kapitänleutnant Heinrich Lehmann-Willenbrock.
    #[sysml::part]
    #[sysml::specializes(TypeViiCBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface and 871 t while submerged."
        #[sysml::attr(redefines = "surfaceDisplacement", default = 769000.0, unit = "kg")]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface and 871 t while submerged."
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
        /// Source: German submarine U-96 (1940) › Design (line 9): "maximum surface speed of 17.7 kn" (17.7 kn = 9.1057 m/s)
        #[sysml::attr(redefines = "maxSurfaceSpeed", default = 9.1057, unit = "m/s")]
        pub max_surface_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (7.6 kn = 3.9098 m/s)
        #[sysml::attr(redefines = "maxSubmergedSpeed", default = 3.9098, unit = "m/s")]
        pub max_submerged_speed: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "when surfaced, she could travel 8500 nmi at 10 kn" (8500 nmi = 15742000 m)
        #[sysml::attr(redefines = "surfaceRange", default = 15742000.0, unit = "m")]
        pub surface_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "the boat could operate for 80 nmi at 4 kn" (80 nmi = 148160 m)
        #[sysml::attr(redefines = "submergedRange", default = 148160.0, unit = "m")]
        pub submerged_range: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "fourteen torpedoes"
        #[sysml::attr(redefines = "torpedoLoad", default = 14.0, dimensionless)]
        pub torpedo_load: f64,
    }
}
