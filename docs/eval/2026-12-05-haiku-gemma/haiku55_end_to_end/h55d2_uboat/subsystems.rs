/// STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints and boat classes.
#[sysml::package(name = "TypeViiUboatSubsystems", require_source)]
#[sysml::import("TypeViiUboatTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Single-hull pressure hull (outer hull is the pressure hull).
    #[sysml::part]
    #[sysml::satisfy(req = OperatingDepthReq, id = "REQ-DEP-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct PressureHull {
        #[sysml::attr(unit = "m", tbd_value = "hull thickness varies by variant; Type VIIC/41 raised it from 18.5 mm to 21 mm, class value not stated")]
        pub hull_thickness: Quantity<f64>,
    }

    /// Diesel engine used for surface propulsion (two per boat).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DieselEngine {
        #[sysml::attr(unit = "W", tbd_value = "KB gives 2800 to 3200 PS total for the two diesels; per-engine rating not stated")]
        pub rated_power_min: Quantity<f64>,
        #[sysml::attr(unit = "W", tbd_value = "KB gives 2800 to 3200 PS total for the two diesels; per-engine rating not stated")]
        pub rated_power_max: Quantity<f64>,
    }

    /// Electric motor used for submerged propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricMotor {
        #[sysml::port]
        pub electric_in: Conjugated<ElectricPowerPort>,
    }

    /// Battery supplying the electric motor (no battery specification in the KB).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Battery {
        #[sysml::attr(unit = "V", tbd_value = "battery voltage not stated in any KB passage")]
        pub voltage: Quantity<f64>,
        #[sysml::port]
        pub electric_out: ElectricPowerPort,
    }

    /// Snorkel mast for running the diesels at periscope depth.
    #[sysml::part]
    #[sysml::satisfy(req = SnorkelSpeedLimitReq, id = "REQ-SNK-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Snorkel {}

    /// 53.3 cm torpedo tube (four bow tubes and one stern tube).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TorpedoTube {
        /// Source: Type VII submarine › Armament (line 21): "four bow and one stern 53.3 cm torpedo tubes"
        #[sysml::attr(unit = "m", default = 0.533)]
        pub caliber: Quantity<f64>,
    }

    /// G7a(TI) steam-driven torpedo.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7aTorpedo {
        /// Source: G7a torpedo (line 3): "Diameter: 533.4 mm (21\")"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"
        #[sysml::attr(unit = "m", default = 7.163)]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "run speed is set per setting (30/40/44 kn); single class value not chosen")]
        pub run_speed: Quantity<f64>,
        /// Source: G7a torpedo (line 3): "Max running distance: 12000 m (30 kn) / 7500 m (40 kn) / 5000 m (44 kn)" (40 kn setting)
        #[sysml::attr(unit = "m", default = 7500.0)]
        pub max_running_distance: Quantity<f64>,
    }

    /// G7e electric torpedo.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct G7eTorpedo {
        /// Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length"
        #[sysml::attr(unit = "m", default = 0.5334)]
        pub diameter: Quantity<f64>,
        /// Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length"
        #[sysml::attr(unit = "m", default = 7.2)]
        pub length: Quantity<f64>,
    }

    /// 8.8 cm SK C/35 quick-firing deck gun.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DeckGun88 {
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "fired a 9.5 kg projectile 88 mm in diameter"
        #[sysml::attr(unit = "m", default = 0.088)]
        pub caliber: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg"
        #[sysml::attr(unit = "kg", default = 776.0)]
        pub mass: Quantity<f64>,
        /// Source: 8.8 cm SK C/35 naval gun › Description (line 7): "produced muzzle velocity of 700 m/s"
        #[sysml::attr(unit = "m/s", default = 700.0)]
        pub muzzle_velocity: Quantity<f64>,
    }

    /// Shared Type VII hardware and class-level data (abstract class).
    #[sysml::part(abstract)]
    #[sysml::connect(interface = ElectricPowerLink, name = "batteryToMotor", from = battery.electric_out, to = electric_motor.electric_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiBoat {
        /// Source: Type VII submarine (line 3): "a very short diving time of 30 seconds"
        #[sysml::attr(unit = "s", default = 30.0)]
        pub diving_time: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by boat; instances carry the value (U-47 753 t, U-96 769 t surfaced)")]
        pub surface_displacement: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; instances carry the value")]
        pub length: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "varies by boat; instances carry the value")]
        pub beam: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "class-level depth limit not stated; instances carry 230 m")]
        pub max_operating_depth: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; instances carry the value")]
        pub max_surface_speed: Quantity<f64>,
        #[sysml::attr(unit = "m/s", tbd_value = "varies by boat; instances carry the value")]
        pub max_submerged_speed: Quantity<f64>,
        #[sysml::part]
        pub pressure_hull: PressureHull,
        #[sysml::part(mult = "2")]
        pub diesel_engine: [DieselEngine; 2],
        #[sysml::part]
        pub electric_motor: ElectricMotor,
        #[sysml::part]
        pub battery: Battery,
        #[sysml::part]
        pub snorkel: Snorkel,
        #[sysml::part(mult = "5")]
        pub torpedo_tube: [TorpedoTube; 5],
        #[sysml::part]
        pub g7a_torpedo: G7aTorpedo,
        #[sysml::part]
        pub g7e_torpedo: G7eTorpedo,
        #[sysml::part]
        pub deck_gun: DeckGun88,
    }

    /// Type VIIB class (specializes the shared Type VII boat).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiB {
        /// Source: Type VII submarine › Subclasses › Type VIIB (line 37): "standard displacement rose only from 500 t to 517 t"
        #[sysml::attr(unit = "kg", default = 517000.0)]
        pub standard_displacement: Quantity<f64>,
    }

    /// Type VIIC class (specializes the shared Type VII boat).
    #[sysml::part(abstract)]
    #[sysml::specializes(TypeViiBoat)]
    #[derive(Debug, Clone, Copy)]
    pub struct TypeViiC {
        /// Source: Type VII submarine › Subclasses › Type VIIC (line 47): "A full frame section of 0.6 m was added in the control room"
        #[sysml::attr(unit = "m", default = 0.6)]
        pub frame_section_length: Quantity<f64>,
    }

    /// U-47, a Type VIIB boat.
    #[sysml::part]
    #[sysml::specializes(TypeViiB)]
    #[derive(Debug, Clone, Copy)]
    pub struct U47 {
        /// Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 753000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a total length of 66.50 m"
        #[sysml::attr(redefines = "length", unit = "m", default = 66.5)]
        pub length: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-47 (1938) › Design (line 11): "capable of operating at depths of up to 230 m"
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        // 17.9 kn x 0.514444 m/s per kn = 9.209 m/s
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum surface speed of 17.9 kn"
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.209)]
        pub max_surface_speed: Quantity<f64>,
        // 8 kn x 0.514444 m/s per kn = 4.116 m/s
        /// Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn"
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 4.116)]
        pub max_submerged_speed: Quantity<f64>,
    }

    /// U-96, a Type VIIC boat.
    #[sysml::part]
    #[sysml::specializes(TypeViiC)]
    #[derive(Debug, Clone, Copy)]
    pub struct U96 {
        /// Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface"
        #[sysml::attr(redefines = "surfaceDisplacement", unit = "kg", default = 769000.0)]
        pub surface_displacement: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a total length of 67.10 m"
        #[sysml::attr(redefines = "length", unit = "m", default = 67.1)]
        pub length: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "a beam of 6.20 m"
        #[sysml::attr(redefines = "beam", unit = "m", default = 6.2)]
        pub beam: Quantity<f64>,
        /// Source: German submarine U-96 (1940) › Design (line 9): "capable of operating at depths of up to 230 m"
        #[sysml::attr(redefines = "maxOperatingDepth", unit = "m", default = 230.0)]
        pub max_operating_depth: Quantity<f64>,
        // 17.7 kn x 0.514444 m/s per kn = 9.106 m/s
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum surface speed of 17.7 kn"
        #[sysml::attr(redefines = "maxSurfaceSpeed", unit = "m/s", default = 9.106)]
        pub max_surface_speed: Quantity<f64>,
        // 7.6 kn x 0.514444 m/s per kn = 3.910 m/s
        /// Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn"
        #[sysml::attr(redefines = "maxSubmergedSpeed", unit = "m/s", default = 3.910)]
        pub max_submerged_speed: Quantity<f64>,
    }
}
