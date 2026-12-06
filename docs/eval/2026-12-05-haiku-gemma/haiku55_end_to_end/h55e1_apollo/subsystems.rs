/// STEP 3 of 4 — Layer 3 (`H55e1ApolloSubsystems`): reusable subsystem blueprints (`part def`),
/// typed by layer-1 ports and satisfying layer-2 requirements. Run `cargo test` before STEP 4.
#[sysml::package(name = "H55e1ApolloSubsystems", require_source)]
#[sysml::import("H55e1ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Abstract rocket engine: thrust and specific impulse shared by every engine.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct RocketEngine {
        #[sysml::attr(unit = "N", tbd_value = "engine thrust not stated in retrieved sources")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "s", tbd_value = "engine specific impulse not stated in retrieved sources")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Saturn V F-1 first-stage engine (five per S-IC). Per-engine thrust is not in the retrieved passages (the 7,500,000 lbf is the stage total).
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Source: Rocketdyne F-1 › Design (line 23): "generating 1500000 lbf of thrust" (1500000 lbf = 6672332.4 N)
        #[sysml::attr(redefines = "thrust", default = 6672332.4, unit = "N")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(redefines = "specificImpulse", unit = "s", tbd_value = "F-1 specific impulse not stated in retrieved sources")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Rocketdyne J-2 engine (five on the S-II).
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 (line 3): "each engine producing 1033.1 kN of thrust in vacuum" (1033.1 kN = 1033100 N, vacuum)
        #[sysml::attr(redefines = "thrust", default = 1033100.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 5): "The engine produced a specific impulse (Isp) of 421 isp in a vacuum" (vacuum value)
        #[sysml::attr(redefines = "specificImpulse", default = 421.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Abstract Saturn V stage: shared stage attributes declared once.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnStage {
        #[sysml::attr(unit = "N", tbd_value = "stage thrust not stated in retrieved sources")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "s", tbd_value = "stage burn time not stated in retrieved sources")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "stage dry mass not stated in retrieved sources")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "stage fueled mass not stated in retrieved sources")]
        pub fueled_mass: Quantity<f64>,
    }

    /// S-IC first stage: five F-1 engines.
    #[sysml::part]
    #[sysml::specializes(SaturnStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Source: Saturn V › Specifications (line 61): "It provided 7,500,000 lbf of thrust at sea level." (7,500,000 lbf = 33361662 N)
        #[sysml::attr(redefines = "thrust", default = 33361662.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(redefines = "burnTime", default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a dry mass of about 303000 lbs." (303000 lb = 137438.5 kg)
        #[sysml::attr(redefines = "dryMass", default = 137438.5, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "When fully fueled at launch, it had a total mass of 4881000 lbs." (4881000 lb = 2213984.3 kg)
        #[sysml::attr(redefines = "fueledMass", default = 2213984.3, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
        #[sysml::part(mult = "5")]
        pub f1_engine: [F1Engine; 5],
    }

    /// S-II second stage: five J-2 engines and the LVDC command input from the Instrument Unit.
    #[sysml::part]
    #[sysml::specializes(SaturnStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The second stage accelerated the Saturn V through the upper atmosphere with 1000000 lbf of thrust in a vacuum." (1000000 lbf = 4448221.6 N, vacuum)
        #[sysml::attr(redefines = "thrust", default = 4448221.6, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (95000 lb = 43091.3 kg)
        #[sysml::attr(redefines = "dryMass", default = 43091.3, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "when fully fueled, it weighed 1037000 lbs" (1037000 lb = 470375.3 kg)
        #[sysml::attr(redefines = "fueledMass", default = 470375.3, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
        #[sysml::port]
        pub cmd_in: Conjugated<CommandPort>,
        #[sysml::part(mult = "5")]
        pub j2_engine: [J2Engine; 5],
    }

    /// S-IVB third stage. Thrust, burn time and mass are not in the retrieved passages (no value invented).
    #[sysml::part]
    #[sysml::specializes(SaturnStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        #[sysml::attr(redefines = "thrust", unit = "N", tbd_value = "stage thrust not given: source states the single J-2 engine thrust (225000 lbf), which is an engine value, not a stage value")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "The S-IVB had a burn time of 165 seconds the first burn"
        #[sysml::attr(redefines = "burnTime", default = 165.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "The S-IVB had a dry mass of about 33600 lbs" (33600 lb = 15240.7 kg)
        #[sysml::attr(redefines = "dryMass", default = 15240.7, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "when fully fueled, weighed about 265600 lbs" (265600 lb = 120474.2 kg)
        #[sysml::attr(redefines = "fueledMass", default = 120474.2, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
        /// Source: Saturn V (line 7): "Douglas Aircraft Company the hydrolox S-IVB third stage, powered by five and one J-2 engines respectively"
        #[sysml::part(mult = "1")]
        pub j2_engine: [J2Engine; 1],
    }

    /// Saturn V Instrument Unit: hosts the LVDC that sequences the stages.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "The IU has a diameter of 260 in" (260 in = 6.604 m)
        #[sysml::attr(default = 6.604, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "a height of 36 in" (36 in = 0.9144 m)
        #[sysml::attr(default = 0.9144, unit = "m")]
        pub height: Quantity<f64>,
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "a weight of around 4500 lb" (4500 lb = 2041.2 kg)
        #[sysml::attr(default = 2041.2, unit = "kg")]
        pub unit_mass: Quantity<f64>,
        #[sysml::port]
        pub cmd_out: CommandPort,
    }

    /// Saturn V launch vehicle: three stages and the Instrument Unit.
    #[sysml::part]
    #[sysml::connect(interface = CommandLink, name = "iuToSII", from = iu.cmd_out, to = s_ii.cmd_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        /// Source: Saturn V (line 5): "At 34.5 meganewtons, it is the fourth most powerful rocket by thrust at launch" (34.5 MN = 34500000 N)
        #[sysml::attr(default = 34500000.0, unit = "N")]
        pub liftoff_thrust: Quantity<f64>,
        #[sysml::part]
        pub s_ic: SIcStage,
        #[sysml::part]
        pub s_ii: SIiStage,
        #[sysml::part]
        pub s_ivb: SIvbStage,
        #[sysml::part]
        pub iu: InstrumentUnit,
    }

    /// Apollo Guidance Computer (one in the CSM, one in the LM).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock." (2.048 MHz = 2048000 Hz)
        #[sysml::attr(default = 2048000.0, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory and 36,864 words of read-only core rope memory."
        #[sysml::attr(default = 2048.0, dimensionless)]
        pub erasable_words: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory and 36,864 words of read-only core rope memory."
        #[sysml::attr(default = 36864.0, dimensionless)]
        pub rope_words: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "Both had cycle times of 11.72 microseconds." (11.72 us = 0.00001172 s)
        #[sysml::attr(default = 0.00001172, unit = "s")]
        pub cycle_time: Quantity<f64>,
        #[sysml::port]
        pub cmd_out: CommandPort,
        #[sysml::port]
        pub status_in: Conjugated<StatusPort>,
    }

    /// Service module: unpressurized, service propulsion, fuel cells and oxygen tanks.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        /// Source: Apollo command and service module › Development history › Construction (line 209): "with a diameter of 12 ft 10 in" (12 ft 10 in = 3.9116 m)
        #[sysml::attr(default = 3.9116, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91188.5 N)
        #[sysml::attr(default = 91188.5, unit = "N")]
        pub sps_thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(default = 314.0, unit = "s")]
        pub sps_specific_impulse: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Spacecraft delta-v: 9200 ft/s" (9200 ft/s = 2804.16 m/s)
        #[sysml::attr(default = 2804.16, unit = "m/s")]
        pub delta_v: Quantity<f64>,
        #[sysml::port]
        pub cmd_in: Conjugated<CommandPort>,
        #[sysml::port]
        pub status_out: StatusPort,
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        #[sysml::part(mult = "2")]
        pub oxygen_tank: [OxygenTank; 2],
    }

    /// Electrical power fuel cell (three per service module).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 30.0, unit = "V")]
        pub voltage: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each measuring 44 in tall by 22 in in diameter and weighing 245 lb" (245 lb = 111.13 kg)
        #[sysml::attr(default = 111.13, unit = "kg")]
        pub cell_mass: Quantity<f64>,
    }

    /// Liquid oxygen tank (two per service module).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen" (326 lb = 147.87 kg)
        #[sysml::attr(default = 147.87, unit = "kg")]
        pub oxygen_mass: Quantity<f64>,
    }

    /// Command and Service Module stack.
    #[sysml::part]
    #[sysml::connect(interface = CommandLink, name = "agcToServiceModule", from = agc.cmd_out, to = service_module.cmd_in)]
    #[sysml::connect(interface = StatusLink, name = "serviceModuleToAgc", from = service_module.status_out, to = agc.status_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        /// Source: Apollo 11 (line 3): "the command module (CM), which housed the three astronauts"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub crew_size: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (54060 lb = 24521.2 kg)
        #[sysml::attr(default = 24521.2, unit = "kg")]
        pub mass: Quantity<f64>,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::part]
        pub service_module: ServiceModule,
    }

    /// Descent propulsion system (DPS) engine of the LM descent stage.
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[sysml::satisfy(req = DpsThrottleRequirement, id = "REQ-DPS-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentEngine {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (10125 lbf = 45038.2 N)
        #[sysml::attr(redefines = "thrust", default = 45038.2, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(redefines = "specificImpulse", default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Ascent propulsion system (APS) engine of the LM ascent stage.
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentEngine {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N)
        #[sysml::attr(redefines = "thrust", default = 15568.8, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS specific impulse: 311 isp"
        #[sysml::attr(redefines = "specificImpulse", default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
    }

    /// LM descent stage: landing propulsion and propellant.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "Mass including propellant: 22,783 lb" (22783 lb = 10334.2 kg)
        #[sysml::attr(default = 10334.2, unit = "kg")]
        pub gross_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (18000 lb = 8164.7 kg)
        #[sysml::attr(default = 8164.7, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        #[sysml::part]
        pub dps: DescentEngine,
    }

    /// LM ascent stage: crew cabin, return propulsion.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, dry: 4740 lb" (4740 lb = 2150.0 kg)
        #[sysml::attr(default = 2150.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (5187 lb = 2352.8 kg)
        #[sysml::attr(default = 2352.8, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        #[sysml::part]
        pub aps: AscentEngine,
    }

    /// Apollo Lunar Module: descent stage, ascent stage and its own guidance computer.
    #[sysml::part]
    #[sysml::satisfy(req = LunarSurfaceStayRequirement, id = "REQ-LM-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_size: Quantity<f64>,
        #[sysml::part]
        pub descent: DescentStage,
        #[sysml::part]
        pub ascent: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Apollo 11 mission: reuses the shared Saturn V, CSM and LM definitions.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11 {
        /// Source: Apollo 11 › Mission › Landing (line 171): "the lunar module had landed safely on the Moon with 216 lb of usable fuel remaining" (216 lb = 97.98 kg)
        #[sysml::attr(default = 97.98, unit = "kg")]
        pub landing_usable_fuel: Quantity<f64>,
        /// Source: Apollo 11 (line 3): "collecting 21.5 kg (47.5 lb) of lunar material"
        #[sysml::attr(default = 21.5, unit = "kg")]
        pub lunar_samples_mass: Quantity<f64>,
        #[sysml::part]
        pub saturn: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Apollo 13 mission: same hardware definitions; mission-specific failure data lives here.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13 {
        /// Source: Apollo 13 › Investigation and response › Review board (line 157): "over the next 130 minutes, entirely depleting the SM's oxygen supply" (130 min = 7800 s)
        #[sysml::attr(default = 7800.0, unit = "s")]
        pub o2_depletion_time: Quantity<f64>,
        /// Source: Apollo 13 › Investigation and response › Review board (line 157): "interrupting communication with Earth for 1.8 seconds"
        #[sysml::attr(default = 1.8, unit = "s")]
        pub comm_interruption: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 111): "the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory" (the 34.23 s burn is at 61:29:43.49 mission time)
        #[sysml::attr(default = 34.23, unit = "s")]
        pub dps_return_burn: Quantity<f64>,
        /// Source: Apollo 13 › Space vehicle (line 49): "Including the spacecraft, the rocket weighed in at 6501733 lb." (6501733 lb = 2949136.5 kg)
        #[sysml::attr(default = 2949136.5, unit = "kg")]
        pub vehicle_mass: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 99): "Ninety-five seconds after Swigert activated those switches"
        #[sysml::attr(default = 95.0, unit = "s")]
        pub fan_activation_to_failure: Quantity<f64>,
        #[sysml::part]
        pub saturn: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }
}
