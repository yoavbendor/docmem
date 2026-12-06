/// Layer 3 (`H55f2ApolloSubsystems`): Saturn V, CSM, LM, AGC and the two mission parts.
#[sysml::package(name = "H55f2ApolloSubsystems", require_source)]
#[sysml::import("H55f2ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Abstract rocket engine: F-1, J-2, SPS, DPS and APS share these features.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct RocketEngine {
        #[sysml::attr(unit = "N", tbd_value = "varies by engine: each engine redefines its own thrust")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "s", tbd_value = "varies by engine: each engine redefines its own specific impulse")]
        pub specific_impulse: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by engine: each engine redefines its own propellant mass")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Saturn V first-stage engine.
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// (converted: 1500000 lbf x 4.448222 N/lbf = 6672333 N, sea-level thrust per engine)
        /// Source: Rocketdyne F-1 › Design (line 13): "generating 1500000 lbf of thrust"
        #[sysml::attr(redefines = "thrust", default = 6672333.0, unit = "N")]
        pub thrust: Quantity<f64>,
    }

    /// Saturn V second-stage engine.
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        #[sysml::attr(redefines = "thrust", unit = "N", tbd_value = "per-engine J-2 thrust not stated; the S-II total of 1000000 lbf in vacuum is for five engines")]
        pub thrust: Quantity<f64>,
    }

    /// CSM service propulsion engine.
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionSystem {
        /// (converted: 20500 lbf x 4.448222 N/lbf = 91188.6 N)
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf"
        #[sysml::attr(redefines = "thrust", default = 91188.6, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(redefines = "specificImpulse", default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// (converted: 40590 lb x 0.45359237 kg/lb = 18411.3 kg)
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine propellants: 40590 lb"
        #[sysml::attr(redefines = "propellantMass", default = 18411.3, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// LM descent propulsion system (throttleable).
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// (converted: 10125 lbf x 4.448222 N/lbf = 45038.3 N)
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf"
        #[sysml::attr(redefines = "thrust", default = 45038.3, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(redefines = "specificImpulse", default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// (converted: 18000 lb x 0.45359237 kg/lb = 8164.7 kg)
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb"
        #[sysml::attr(redefines = "propellantMass", default = 8164.7, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(dimensionless, default = 0.1)]
        pub throttle_min: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust"
        #[sysml::attr(dimensionless, default = 0.6)]
        pub throttle_max: Quantity<f64>,
    }

    /// LM ascent propulsion system.
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentPropulsionSystem {
        /// (converted: 3500 lbf x 4.448222 N/lbf = 15568.8 N)
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf"
        #[sysml::attr(redefines = "thrust", default = 15568.8, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS specific impulse: 311 isp"
        #[sysml::attr(redefines = "specificImpulse", default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// (converted: 5187 lb x 0.45359237 kg/lb = 2352.8 kg)
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb"
        #[sysml::attr(redefines = "propellantMass", default = 2352.8, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Abstract Saturn V stage.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVStage {
        #[sysml::attr(unit = "s", tbd_value = "varies by stage: each stage redefines its own burn time")]
        pub burn_time: Quantity<f64>,
    }

    /// S-IC first stage (five F-1 engines).
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(redefines = "burnTime", default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::part(mult = "5")]
        pub f1_engine: [F1Engine; 5],
        #[sysml::port]
        pub upper_out: StagePort,
    }

    /// S-II second stage (five J-2 engines).
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIIStage {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::part(mult = "5")]
        pub j2_engine: [J2Engine; 5],
        #[sysml::port]
        pub lower_in: Conjugated<StagePort>,
        #[sysml::port]
        pub upper_out: StagePort,
    }

    /// S-IVB third stage.
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIVBStage {
        #[sysml::attr(redefines = "burnTime", unit = "s", tbd_value = "S-IVB has two burns (165 s first, 312 s second), so no single burn time is modelled")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V (line 5): "powered by five and one J-2 engines respectively"
        #[sysml::part(mult = "1")]
        pub j2_engine: [J2Engine; 1],
        #[sysml::port]
        pub lower_in: Conjugated<StagePort>,
    }

    /// Saturn V instrument unit.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        /// (converted: 4500 lb x 0.45359237 kg/lb = 2041.2 kg)
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "a weight of around 4500 lb"
        #[sysml::attr(unit = "kg", default = 2041.2)]
        pub mass: Quantity<f64>,
    }

    /// Saturn V launch vehicle, shared by Apollo 11 and Apollo 13.
    #[sysml::part]
    #[sysml::connect(interface = StageLink, name = "s1ToS2", from = s_ic.upper_out, to = s_ii.lower_in)]
    #[sysml::connect(interface = StageLink, name = "s2ToS4B", from = s_ii.upper_out, to = s_ivb.lower_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        /// Source: Saturn V › Specifications (line 61): "with a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(unit = "kg", default = 140000.0)]
        pub leo_payload: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "could send about 43500 kg to the Moon"
        #[sysml::attr(unit = "kg", default = 43500.0)]
        pub lunar_payload: Quantity<f64>,
        /// Source: Saturn V (line 5): "At 34.5 meganewtons, it is the fourth most powerful rocket by thrust at launch"
        #[sysml::attr(unit = "N", default = 34500000.0)]
        pub liftoff_thrust: Quantity<f64>,
        #[sysml::part]
        pub s_ic: SIcStage,
        #[sysml::part]
        pub s_ii: SIIStage,
        #[sysml::part]
        pub s_ivb: SIVBStage,
        #[sysml::part]
        pub instrument_unit: InstrumentUnit,
    }

    /// Apollo guidance computer (one in the CM, one in the LM).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer (line 3): "The AGC has a 16-bit word length"
        #[sysml::attr(dimensionless, default = 16.0)]
        pub word_length: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory"
        #[sysml::attr(dimensionless, default = 2048.0)]
        pub erasable_words: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "36,864 words of read-only core rope memory"
        #[sysml::attr(dimensionless, default = 36864.0)]
        pub rope_words: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock."
        #[sysml::attr(unit = "Hz", default = 2048000.0)]
        pub clock_frequency: Quantity<f64>,
    }

    /// One fuel cell of the CSM electrical power system.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "W", default = 1400.0)]
        pub rated_power: Quantity<f64>,
    }

    /// One cryogenic oxygen tank of the service module.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// (converted: 26 in = 0.6604 m)
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen"
        #[sysml::attr(unit = "m", default = 0.6604)]
        pub diameter: Quantity<f64>,
        /// (converted: 326 lb x 0.45359237 kg/lb = 147.9 kg)
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen"
        #[sysml::attr(unit = "kg", default = 147.9)]
        pub propellant_mass: Quantity<f64>,
    }

    /// CSM service module: propulsion, fuel cells and oxygen tanks.
    #[sysml::part]
    #[sysml::satisfy(req = O2TankFractionReq, id = "APOLLO-REQ-002")]
    #[sysml::satisfy(req = FuelCellsOperationalReq, id = "APOLLO-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        #[sysml::port]
        pub power_out: PowerPort,
        #[sysml::part]
        pub sps: ServicePropulsionSystem,
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        #[sysml::part(mult = "2")]
        pub o2_tank: [OxygenTank; 2],
    }

    /// CSM command module (crew cabin, reentry).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Command and service module (Columbia for Apollo 11; the Apollo 13 CSM).
    #[sysml::part]
    #[sysml::connect(interface = UmbilicalPowerLink, name = "umbilicalPower", from = sm.power_out, to = cm.power_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        /// Source: Apollo command and service module (line 3): "which carried a crew of three astronauts"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub crew_size: Quantity<f64>,
        /// (converted: 24.8 ft x 0.3048 m/ft = 7.559 m)
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Length: 24.8 ft"
        #[sysml::attr(unit = "m", default = 7.559)]
        pub length: Quantity<f64>,
        /// (converted: 12.8 ft x 0.3048 m/ft = 3.9014 m)
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Diameter: 12.8 ft"
        #[sysml::attr(unit = "m", default = 3.9014)]
        pub diameter: Quantity<f64>,
        /// (converted: 54060 lb x 0.45359237 kg/lb = 24521.2 kg)
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb"
        #[sysml::attr(unit = "kg", default = 24521.2)]
        pub mass: Quantity<f64>,
        #[sysml::part]
        pub cm: CommandModule,
        #[sysml::part]
        pub sm: ServiceModule,
        #[sysml::port]
        pub docking: DockingPort,
    }

    /// LM descent stage (landing propulsion).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
    }

    /// LM ascent stage (crew cabin, ascent propulsion).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub crew_size: Quantity<f64>,
        /// (converted: 4740 lb x 0.45359237 kg/lb = 2150.0 kg)
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, dry: 4740 lb"
        #[sysml::attr(unit = "kg", default = 2150.0)]
        pub dry_mass: Quantity<f64>,
        #[sysml::part]
        pub aps: AscentPropulsionSystem,
    }

    /// Apollo Lunar Module.
    #[sysml::part]
    #[sysml::satisfy(req = LmSurfaceStayReq, id = "APOLLO-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::attr(unit = "kg", tbd_value = "LM total mass is listed only inside the descent-stage block, so it is not taken as LM gross mass")]
        pub gross_mass: Quantity<f64>,
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::port]
        pub docking: Conjugated<DockingPort>,
    }

    /// Apollo 11 mission (Saturn V AS-506, CSM Columbia, LM Eagle).
    #[sysml::part]
    #[sysml::connect(interface = DockingLink, name = "csmToLmDocking", from = csm.docking, to = lm.docking)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {
        /// Source: Apollo 11 › Mission › Launch and flight to lunar orbit (line 139): "took about 5 minutes and 47 seconds"
        #[sysml::attr(unit = "s", default = 347.0)]
        pub tli_burn_duration: Quantity<f64>,
        /// (converted: 216 lb x 0.45359237 kg/lb = 98.0 kg)
        /// Source: Apollo 11 › Mission › Landing (line 167): "with 216 lb of usable fuel remaining"
        #[sysml::attr(unit = "kg", default = 98.0)]
        pub landing_fuel_remaining: Quantity<f64>,
        /// Source: Apollo 11 (line 5): "collecting 21.5 kg (47.5 lb) of lunar material"
        #[sysml::attr(unit = "kg", default = 21.5)]
        pub lunar_sample_mass: Quantity<f64>,
        #[sysml::part]
        pub saturn_v: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Apollo 13 mission (service module oxygen tank failure, LM used as lifeboat).
    #[sysml::part]
    #[sysml::connect(interface = DockingLink, name = "csmToLmDocking", from = csm.docking, to = lm.docking)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {
        /// (two days = 172800 s)
        /// Source: Apollo 13 (line 9): "exploded two days into the mission"
        #[sysml::attr(unit = "s", default = 172800.0)]
        pub o2_tank_failure_time: Quantity<f64>,
        /// (130 min = 7800 s)
        /// Source: Apollo 13 › Investigation and response › Review board (line 157): "over the next 130 minutes, entirely depleting the SM's oxygen supply"
        #[sysml::attr(unit = "s", default = 7800.0)]
        pub o2_depletion_time: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 111): "the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory"
        #[sysml::attr(unit = "s", default = 34.23)]
        pub dps_return_burn_duration: Quantity<f64>,
        /// (converted: 4 min 23 s = 263 s)
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 115): "The burn, at 79:27:38.95, lasted four minutes and 23 seconds."
        #[sysml::attr(unit = "s", default = 263.0)]
        pub pc2_burn_duration: Quantity<f64>,
        /// (converted: 6501733 lb x 0.45359237 kg/lb = 2949136.5 kg)
        /// Source: Apollo 13 › Space vehicle (line 49): "the rocket weighed in at 6501733 lb"
        #[sysml::attr(unit = "kg", default = 2949136.5)]
        pub stack_mass: Quantity<f64>,
        /// (converted: 90 h = 324000 s)
        /// Source: Apollo Lunar Module › History › Production flights (line 71): "actually stretched to support three astronauts for 90 hours"
        #[sysml::attr(unit = "s", default = 324000.0)]
        pub lm_lifeboat_duration: Quantity<f64>,
        #[sysml::part]
        pub saturn_v: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }
}
