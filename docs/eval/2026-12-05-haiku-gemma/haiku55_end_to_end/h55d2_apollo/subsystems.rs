/// STEP 3 of 4 — Layer 3 (`H55d2ApolloSubsystems`): Saturn V, CSM, LM, AGC and the two mission parts.
#[sysml::package(name = "H55d2ApolloSubsystems", require_source)]
#[sysml::import("H55d2ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Saturn V stage blueprint shared by S-IC, S-II and S-IVB.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVStage {
        #[sysml::attr(unit = "N", tbd_value = "per-stage thrust is set by each stage")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "s", tbd_value = "per-stage burn time is set by each stage")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "per-stage dry mass is set by each stage")]
        pub dry_mass: Quantity<f64>,
    }

    /// Rocketdyne F-1 first-stage engine.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        #[sysml::attr(unit = "N", tbd_value = "per-engine F-1 thrust for Apollo 11/13 is not stated; the only F-1 thrust in the KB is the Apollo 15 average")]
        pub thrust: Quantity<f64>,
    }

    /// Rocketdyne J-2 engine (S-II and S-IVB).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 (line 5): "each engine producing 1033.1 kN of thrust in vacuum"
        #[sysml::attr(unit = "N", default = 1033100.0)]
        pub thrust: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 5): "The engine produced a specific impulse (Isp) of 421 isp in a vacuum"
        #[sysml::attr(unit = "s", default = 421.0)]
        pub specific_impulse: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 5): "had a mass of approximately 3942 lb" (3942 lb = 1788.1 kg)
        #[sysml::attr(unit = "kg", default = 1788.1)]
        pub mass: Quantity<f64>,
    }

    /// S-IC first stage.
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Source: Saturn V › Specifications (line 61): "It provided 7,500,000 lbf of thrust at sea level." (7,500,000 lbf = 33361662 N)
        #[sysml::attr(redefines = "thrust", unit = "N", default = 33361662.0)]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 150.0)]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a dry mass of about 303000 lbs." (303000 lb = 136458.8 kg)
        #[sysml::attr(redefines = "dryMass", unit = "kg", default = 136458.8)]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC was powered by five Rocketdyne F-1 engines arrayed in a quincunx."
        #[sysml::part(mult = "5")]
        pub f1_engine: [F1Engine; 5],
    }

    /// S-II second stage.
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The second stage accelerated the Saturn V through the upper atmosphere with 1000000 lbf of thrust in a vacuum." (1000000 lbf = 4448221.6 N)
        #[sysml::attr(redefines = "thrust", unit = "N", default = 4448221.6)]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 395.0)]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (95000 lb = 43091.3 kg)
        #[sysml::attr(redefines = "dryMass", unit = "kg", default = 43091.3)]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "it had five Rocketdyne J-2 engines arranged similarly to the S-IC"
        #[sysml::part(mult = "5")]
        pub j2_engine: [J2Engine; 5],
    }

    /// S-IVB third stage.
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        #[sysml::attr(redefines = "thrust", unit = "N", tbd_value = "S-IVB thrust is not stated in the verified passages")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Mission profile › S-IVB sequence (line 171): "The third stage burned for about 2.5 minutes until first cutoff" (2.5 min = 150 s)
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 150.0)]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(redefines = "dryMass", unit = "kg", tbd_value = "S-IVB dry mass is not stated in the verified passages")]
        pub dry_mass: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 5): "one J-2 was used on the S-IVB upper stage used on both the Saturn IB and Saturn V"
        #[sysml::part(mult = "1")]
        pub j2_engine: [J2Engine; 1],
    }

    /// Instrument Unit: carries the Launch Vehicle Digital Computer that sequences the stages.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The stage switch selector can provide up to 112 individual outputs in response to the appropriate commands."
        #[sysml::attr(dimensionless, default = 112.0)]
        pub stage_switch_outputs: f64,
    }

    /// Saturn V launch vehicle: three stages plus the Instrument Unit.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        #[sysml::part]
        pub s_ic: SIcStage,
        #[sysml::part]
        pub s_ii: SIiStage,
        #[sysml::part]
        pub s_ivb: SIvbStage,
        #[sysml::part]
        pub iu: InstrumentUnit,
    }

    /// Apollo Guidance Computer (one in the CM, one in the LM).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer (line 3): "The AGC has a 16-bit word length"
        #[sysml::attr(dimensionless, default = 16.0)]
        pub word_length: f64,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory"
        #[sysml::attr(dimensionless, default = 2048.0)]
        pub erasable_words: f64,
        /// Source: Apollo Guidance Computer (line 3): "and 36,864 words of read-only core rope memory"
        #[sysml::attr(dimensionless, default = 36864.0)]
        pub rope_words: f64,
        /// Source: Apollo Guidance Computer (line 3): "Both had cycle times of 11.72 microseconds."
        #[sysml::attr(unit = "s", default = 11.72e-6)]
        pub cycle_time: Quantity<f64>,
    }

    /// Fuel cell of the service module electrical power system.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "W", default = 1400.0)]
        pub power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "V", default = 30.0)]
        pub voltage: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "three fuel cells, each measuring 44 in tall by 22 in in diameter and weighing 245 lb" (245 lb = 111.1 kg)
        #[sysml::attr(unit = "kg", default = 111.1)]
        pub mass: Quantity<f64>,
    }

    /// Liquid oxygen tank of the service module (supplies fuel cells and ECS).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen" (326 lb = 147.9 kg)
        #[sysml::attr(unit = "kg", default = 147.9)]
        pub liquid_oxygen_mass: Quantity<f64>,
    }

    /// Service Propulsion System engine.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionEngine {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91188.5 N)
        #[sysml::attr(unit = "N", default = 91188.5)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(unit = "s", default = 314.0)]
        pub specific_impulse: Quantity<f64>,
    }

    /// Command module: crew cabin, guidance computer and power input.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Service module: fuel cells, oxygen tanks, service propulsion and power output.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        #[sysml::port]
        pub power_out: PowerPort,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks"
        #[sysml::part(mult = "2")]
        pub oxygen_tank: [OxygenTank; 2],
        #[sysml::part]
        pub sps: ServicePropulsionEngine,
    }

    /// Command and Service Module (CSM).
    #[sysml::part]
    #[sysml::connect(
        interface = PowerLink,
        name = "smToCmPower",
        from = service_module.power_out,
        to = command_module.power_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (54060 lb = 24521.2 kg)
        #[sysml::attr(unit = "kg", default = 24521.2)]
        pub mass: Quantity<f64>,
    }

    /// Descent Propulsion System engine (throttleable).
    #[sysml::part]
    #[sysml::satisfy(req = DpsThrottleRangeReq, id = "APOLLO-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionEngine {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust" (10125 lbf = 45038.2 N)
        #[sysml::attr(unit = "N", default = 45038.2)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(unit = "s", default = 311.0)]
        pub specific_impulse: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (18000 lb = 8164.7 kg)
        #[sysml::attr(unit = "kg", default = 8164.7)]
        pub propellant_mass: Quantity<f64>,
    }

    /// LM descent stage.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        #[sysml::part]
        pub dps_engine: DescentPropulsionEngine,
    }

    /// LM ascent stage: crew cabin, ascent propulsion and RCS.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 145): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N)
        #[sysml::attr(unit = "N", default = 15568.8)]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 145): "RCS thrusters: Sixteen × 100 lbf in four quads"
        #[sysml::attr(dimensionless, default = 16.0)]
        pub rcs_thruster_count: f64,
    }

    /// Lunar Module (LM).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 145): "Crew: 2"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub crew: f64,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "Mass including propellant: 22,783 lb" (22783 lb = 10334.2 kg)
        #[sysml::attr(unit = "kg", default = 10334.2)]
        pub gross_mass: Quantity<f64>,
    }

    /// Common Apollo mission class: the shared Saturn V, CSM and LM usages.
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

    /// Apollo 11 mission: specializes the shared mission class (Saturn V, CSM and LM).
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {
        /// Source: Apollo 11 › Mission › Landing (line 175): "about 12 minutes and 35 seconds after the start of its powered descent" (12 min 35 s = 755 s)
        #[sysml::attr(unit = "s", default = 755.0)]
        pub powered_descent_duration: Quantity<f64>,
        /// Source: Apollo 11 › Mission › Landing (line 175): "with 216 lb of usable fuel remaining" (216 lb = 98.0 kg)
        #[sysml::attr(unit = "kg", default = 98.0)]
        pub fuel_remaining_at_landing: Quantity<f64>,
    }

    /// Apollo 13 mission: specializes the shared mission class (Saturn V, CSM and LM).
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 101): "The accident happened at 55:54:53" (55:54:53 = 201293 s)
        #[sysml::attr(unit = "s", default = 201293.0)]
        pub accident_mission_time: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 101): "Ninety-five seconds after Swigert activated those switches"
        #[sysml::attr(unit = "s", default = 95.0)]
        pub stir_to_accident_delay: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 101): "Communications and telemetry to Earth were lost for 1.8 seconds"
        #[sysml::attr(unit = "s", default = 1.8)]
        pub comm_blackout: Quantity<f64>,
        /// Source: Apollo 13 › Investigation and response › Review board (line 157): "over the next 130 minutes, entirely depleting the SM's oxygen supply" (130 min = 7800 s)
        #[sysml::attr(unit = "s", default = 7800.0)]
        pub tank1_depletion_time: Quantity<f64>,
    }
}
