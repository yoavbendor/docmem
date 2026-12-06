/// STEP 3 of 4 — Layer 3 (`H55e2ApolloSubsystems`): reusable hardware definitions and the two mission parts.
#[sysml::package(name = "H55e2ApolloSubsystems", require_source)]
#[sysml::import("H55e2ApolloTypes::*")]
#[sysml::import("SI::*")]
#[sysml::import("ScalarValues::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Rocketdyne F-1 › Design › F-1 improvements (line 35)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Source: Rocketdyne F-1 › Design › F-1 improvements (line 35): "Thrust (average, per engine, sea level liftoff): 1553200 lbf" (converted: 1553200 lbf x 4.4482216 N/lbf)
        #[sysml::attr(default = 6908978.0, unit = "N")]
        pub thrust_sea_level: Quantity<f64>,
    }

    /// Provenance: Rocketdyne J-2 (line 3)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 (line 3): "each engine producing 1033.1 kN of thrust in vacuum"
        #[sysml::attr(default = 1033100.0, unit = "N")]
        pub thrust_vacuum: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 3): "produced a specific impulse (Isp) of 421 isp in a vacuum" (source writes 'isp' with no unit label; seconds taken as the unit)
        #[sysml::attr(default = 421.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 3): "had a mass of approximately 3942 lb" (converted: 3942 lb x 0.45359237 kg/lb)
        #[sysml::attr(default = 1788.1, unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications (line 61), S-IC first stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC was powered by five Rocketdyne F-1 engines"
        #[sysml::part(mult = "5")]
        pub f1_engine: [F1Engine; 5],
    }

    /// Provenance: Saturn V › Specifications › S-II second stage (line 87)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "it had five Rocketdyne J-2 engines arranged similarly to the S-IC"
        #[sysml::part(mult = "5")]
        pub j2_engine: [J2Engine; 5],
        #[sysml::port]
        pub cmd_in: Conjugated<CommandPort>,
    }

    /// Provenance: Rocketdyne J-2 (line 3), S-IVB third stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        /// Source: Rocketdyne J-2 (line 3): "one J-2 was used on the S-IVB upper stage"
        #[sysml::part(mult = "1")]
        pub j2_engine: [J2Engine; 1],
    }

    /// Provenance: Saturn V › Specifications (line 61), Instrument Unit
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "a weight of around 4500 lb" (converted: 4500 lb x 0.45359237 kg/lb)
        #[sysml::attr(default = 2041.2, unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications (line 61)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        /// Source: Saturn V › Specifications (line 61): "with a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(default = 140000.0, unit = "kg")]
        pub leo_payload_capacity: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "could send about 43500 kg to the Moon"
        #[sysml::attr(default = 43500.0, unit = "kg")]
        pub lunar_payload_capacity: Quantity<f64>,
        #[sysml::part]
        pub s_ic: SIcStage,
        #[sysml::part]
        pub s_ii: SIiStage,
        #[sysml::part]
        pub s_ivb: SIvbStage,
        #[sysml::part]
        pub instrument_unit: InstrumentUnit,
    }

    /// Provenance: Apollo command and service module › Development history › Electrical power system (line 237)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen" (converted: 326 lb x 0.45359237 kg/lb)
        #[sysml::attr(default = 147.9, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W)
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 30.0, unit = "V")]
        pub voltage: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionSystem {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (converted: 20500 lbf x 4.4482216 N/lbf)
        #[sysml::attr(default = 91188.5, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history (line 237), service module
    #[sysml::part]
    #[sysml::satisfy(req = FuelCellsOperationalReq, id = "REQ-H55E2-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "Electrical power was produced by three fuel cells"
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks"
        #[sysml::part(mult = "2")]
        pub oxygen_tank: [OxygenTank; 2],
        #[sysml::part]
        pub sps: ServicePropulsionSystem,
    }

    /// Provenance: Apollo Guidance Computer › Design (line 31)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock." (2.048 MHz = 2048000 Hz)
        #[sysml::attr(default = 2048000.0, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
        /// Source: Apollo Guidance Computer › Design › Logic hardware (line 31): "the later Block II version (used in the crewed flights) used about 2,800 ICs"
        #[sysml::attr(default = 2800.0, dimensionless)]
        pub ic_count: f64,
        #[sysml::port]
        pub throttle_out: CommandPort,
    }

    /// Provenance: Apollo command and service module › Development history › Cabin interior arrangement (line 109)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        /// Source: Apollo 11 › Background (line 25): "a command module (CM) with a cabin for the three astronauts"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub crew_size: f64,
    }

    /// Provenance: Apollo command and service module (line 237), CSM
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Provenance: Descent propulsion system (line 3)
    #[sysml::part]
    #[sysml::satisfy(req = DpsThrottleReq, id = "REQ-H55E2-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust" (converted: 10125 lbf x 4.4482216 N/lbf)
        #[sysml::attr(default = 45038.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Descent stage (line 149)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
        #[sysml::port]
        pub throttle_in: Conjugated<CommandPort>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage (line 85)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (converted: 3500 lbf x 4.4482216 N/lbf)
        #[sysml::attr(default = 15568.8, unit = "N")]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS specific impulse: 311 isp" (source writes 'isp' with no unit label; seconds taken as the unit)
        #[sysml::attr(default = 311.0, unit = "s")]
        pub aps_specific_impulse: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module (line 11)
    #[sysml::part]
    #[sysml::connect(interface = CommandLink, name = "agcToDescentEngine", from = agc.throttle_out, to = descent_stage.throttle_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_size: f64,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
    }

    /// Abstract mission: the shared Saturn V, CSM and LM composition used by every Apollo mission.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloMission {
        #[sysml::part]
        pub saturn_v: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Mission part: Apollo 11. Specializes the shared mission; mission facts live here.
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {
        /// Source: Apollo 11 › Mission › Launch and flight to lunar orbit (line 139): "which took about 5 minutes and 47 seconds" (5 min 47 s = 347 s)
        #[sysml::attr(default = 347.0, unit = "s")]
        pub tli_burn_duration: Quantity<f64>,
        /// Source: Apollo 11 › Mission › Landing (line 167): "about 12 minutes and 35 seconds after the start of its powered descent" (12 min 35 s = 755 s)
        #[sysml::attr(default = 755.0, unit = "s")]
        pub powered_descent_duration: Quantity<f64>,
    }

    /// Mission part: Apollo 13. The service module oxygen tank explosion two days into the mission is a
    /// mission fact kept on this part (Apollo 13 (line 9)), not on the shared CSM.
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 113): "The burn, at 79:27:38.95, lasted four minutes and 23 seconds." (4 min 23 s = 263 s)
        #[sysml::attr(default = 263.0, unit = "s")]
        pub pc2_burn_duration: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 113): "the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory"
        #[sysml::attr(default = 34.23, unit = "s")]
        pub return_burn_duration: Quantity<f64>,
    }
}
