/// Layer 3 (`H55f1ApolloSubsystems`): reusable hardware definitions and the two mission instances.
#[sysml::package(name = "H55f1ApolloSubsystems", require_source)]
#[sysml::import("H55f1ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Saturn V › Specifications › S-IC first stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        #[sysml::attr(unit = "N", tbd_value = "per-engine F-1 thrust for the Apollo 11/13 configuration is not stated in the verified sources")]
        pub thrust: Quantity<f64>,
    }

    /// Provenance: Rocketdyne J-2 (line 3)
    #[sysml::part]
    #[sysml::satisfy(req = J2RestartReq, id = "REQ-J2-RESTART-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 (line 3): "each engine producing 1033.1 kN of thrust in vacuum"
        #[sysml::attr(unit = "N", default = 1033100.0)]
        pub vacuum_thrust: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 3): "The engine produced a specific impulse (Isp) of 421 isp in a vacuum"
        #[sysml::attr(unit = "s", default = 421.0)]
        pub vacuum_isp: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 3): "had a mass of approximately 3942 lb" (3942 lb converted to kg)
        #[sysml::attr(unit = "kg", default = 1788.06)]
        pub mass: Quantity<f64>,
    }

    /// Shared features of the two multi-engine booster stages (abstract class; each stage redefines its values).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct BoosterStage {
        #[sysml::attr(unit = "kg", tbd_value = "varies by stage; each stage redefines it")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "varies by stage; each stage redefines it")]
        pub loaded_mass: Quantity<f64>,
        #[sysml::attr(unit = "s", tbd_value = "varies by stage; each stage redefines it")]
        pub burn_time: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-IC first stage
    #[sysml::part]
    #[sysml::specializes(BoosterStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SicStage {
        #[sysml::part(mult = "5")]
        pub f1_engine: [F1Engine; 5],
        /// Source: Saturn V › Specifications (line 61): "It provided 7,500,000 lbf of thrust at sea level." (converted to N)
        #[sysml::attr(unit = "N", default = 33361662.0)]
        pub sea_level_thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a dry mass of about 303000 lbs." (converted to kg)
        #[sysml::attr(redefines = "dryMass", default = 137438.5, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "When fully fueled at launch, it had a total mass of 4881000 lbs." (converted to kg)
        #[sysml::attr(redefines = "loadedMass", default = 2213982.4, unit = "kg")]
        pub loaded_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(redefines = "burnTime", default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-II second stage
    #[sysml::part]
    #[sysml::specializes(BoosterStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SiiStage {
        #[sysml::part(mult = "5")]
        pub j2_engine: [J2Engine; 5],
        #[sysml::port]
        pub seq_in: Conjugated<CommandPort>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "accelerated the Saturn V through the upper atmosphere with 1000000 lbf of thrust in a vacuum" (converted to N)
        #[sysml::attr(unit = "N", default = 4448221.6)]
        pub vacuum_thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (converted to kg)
        #[sysml::attr(redefines = "dryMass", default = 43091.3, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "when fully fueled, it weighed 1037000 lbs" (converted to kg)
        #[sysml::attr(redefines = "loadedMass", default = 470375.3, unit = "kg")]
        pub loaded_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
    }

    /// Provenance: Saturn V › Mission profile › S-IVB sequence (line 171)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SivbStage {
        #[sysml::part]
        pub j2_engine: J2Engine,
        #[sysml::port]
        pub seq_in: Conjugated<CommandPort>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "The S-IVB had a burn time of 165 seconds the first burn"
        #[sysml::attr(unit = "s", default = 165.0)]
        pub first_burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "and 312 seconds for the second burn" (second burn = trans-lunar injection)
        #[sysml::attr(unit = "s", default = 312.0)]
        pub tli_burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "The S-IVB had a dry mass of about 33600 lbs" (converted to kg)
        #[sysml::attr(unit = "kg", default = 15240.6)]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "when fully fueled, weighed about 265600 lbs" (converted to kg)
        #[sysml::attr(unit = "kg", default = 120474.1)]
        pub loaded_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "Its single J-2 engine produced 225000 lbf of thrust." (converted to N)
        #[sysml::attr(unit = "N", default = 1000849.9)]
        pub thrust: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › Instrument unit (line 125)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        #[sysml::port]
        pub seq_out: CommandPort,
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "The IU has a diameter of 260 in" (converted to m)
        #[sysml::attr(unit = "m", default = 6.604)]
        pub diameter: Quantity<f64>,
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "a height of 36 in" (converted to m)
        #[sysml::attr(unit = "m", default = 0.9144)]
        pub height: Quantity<f64>,
        /// Source: Saturn V › Specifications › Instrument unit (line 125): "a weight of around 4500 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 2041.2)]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications (line 61)
    #[sysml::part]
    #[sysml::connect(interface = CommandLink, name = "iuToS2", from = instrument_unit.seq_out, to = s_ii.seq_in)]
    #[sysml::connect(interface = CommandLink, name = "iuToS4B", from = instrument_unit.seq_out, to = s_ivb.seq_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnV {
        #[sysml::part]
        pub s_ic: SicStage,
        #[sysml::part]
        pub s_ii: SiiStage,
        #[sysml::part]
        pub s_ivb: SivbStage,
        #[sysml::part]
        pub instrument_unit: InstrumentUnit,
        /// Source: Saturn V › Specifications (line 61): "the Saturn V stood 363 ft tall" (363 ft converted to m)
        #[sysml::attr(unit = "m", default = 110.64)]
        pub height: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "had a diameter of 33 ft at its base" (33 ft converted to m)
        #[sysml::attr(unit = "m", default = 10.0584)]
        pub diameter: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(unit = "kg", default = 140000.0)]
        pub payload_to_leo: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "could send about 43500 kg to the Moon"
        #[sysml::attr(unit = "kg", default = 43500.0)]
        pub payload_to_moon: Quantity<f64>,
        /// Source: Saturn V (line 5): "At 34.5 meganewtons, it is the fourth most powerful rocket by thrust at launch" (34.5 MN = 34500000 N)
        #[sysml::attr(unit = "N", default = 34500000.0)]
        pub liftoff_thrust: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Electrical power system (line 237)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W)
        #[sysml::attr(unit = "W", default = 1400.0)]
        pub rated_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "V", default = 30.0)]
        pub output_voltage: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "weighing 245 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 111.13)]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Electrical power system (line 237)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (converted to kg)
        #[sysml::attr(unit = "kg", default = 147.87)]
        pub liquid_oxygen_mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionSystem {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (converted to N)
        #[sysml::attr(unit = "N", default = 91188.55)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(unit = "s", default = 314.0)]
        pub isp: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Electrical power system (line 237)
    #[sysml::part]
    #[sysml::satisfy(req = FuelCellOperationalReq, id = "REQ-CSM-EPS-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        #[sysml::part(mult = "2")]
        pub oxygen_tank: [OxygenTank; 2],
        #[sysml::part]
        pub sps: ServicePropulsionSystem,
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Provenance: Apollo command and service module (line 3)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        /// Source: Apollo command and service module (line 3): "carried a crew of three astronauts"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub crew_size: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part]
    #[sysml::connect(interface = PowerLink, name = "smToCm", from = service_module.power_out, to = command_module.power_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Length: 24.8 ft" (converted to m)
        #[sysml::attr(unit = "m", default = 7.559)]
        pub length: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Diameter: 12.8 ft" (converted to m)
        #[sysml::attr(unit = "m", default = 3.9014)]
        pub diameter: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 24521.2)]
        pub mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Spacecraft delta-v: 9200 ft/s" (converted to m/s)
        #[sysml::attr(unit = "m/s", default = 2804.16)]
        pub delta_v: Quantity<f64>,
    }

    /// Provenance: Descent propulsion system › Requirements (line 7)
    #[sysml::part]
    #[sysml::satisfy(req = DpsThrottleReq, id = "REQ-DPS-THROTTLE-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (converted to N)
        #[sysml::attr(unit = "N", default = 45038.25)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(unit = "s", default = 311.0)]
        pub isp: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 8164.66)]
        pub propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" (10% as fraction)
        #[sysml::attr(dimensionless, default = 0.10)]
        pub min_throttle: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" (60% as fraction)
        #[sysml::attr(dimensionless, default = 0.60)]
        pub max_throttle: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Descent stage (line 149)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "Mass including propellant: 22,783 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 10334.2)]
        pub mass_with_propellant: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage (line 85)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (converted to N)
        #[sysml::attr(unit = "N", default = 15568.78)]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS specific impulse: 311 isp"
        #[sysml::attr(unit = "s", default = 311.0)]
        pub aps_isp: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 2352.78)]
        pub aps_propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, dry: 4740 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 2150.03)]
        pub dry_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, gross: 10300 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 4672.0)]
        pub gross_mass: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage (line 85)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub crew_size: Quantity<f64>,
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Provenance: Apollo Guidance Computer (line 3)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer (line 3): "The AGC has a 16-bit word length"
        #[sysml::attr(dimensionless, default = 16.0)]
        pub word_length: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory"
        #[sysml::attr(dimensionless, default = 2048.0)]
        pub erasable_memory_words: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "36,864 words of read-only core rope memory"
        #[sysml::attr(dimensionless, default = 36864.0)]
        pub rope_memory_words: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock" (2.048 MHz = 2048000 Hz)
        #[sysml::attr(unit = "Hz", default = 2048000.0)]
        pub clock_frequency: Quantity<f64>,
    }

    /// Shared hardware of one lunar mission (abstract class; Apollo 11 and Apollo 13 specialize it).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloMission {
        #[sysml::part]
        pub saturn: SaturnV,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
    }

    /// Provenance: Apollo 11 › Mission › Launch and flight to lunar orbit (line 139)
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11 {
        /// Source: Apollo 11 › Mission › Launch and flight to lunar orbit (line 139): "which took about 5 minutes and 47 seconds" (347 s)
        #[sysml::attr(unit = "s", default = 347.0)]
        pub tli_burn_time: Quantity<f64>,
        /// Source: Apollo 11 › Mission › Landing (line 171): "about 12 minutes and 35 seconds after the start of its powered descent" (755 s)
        #[sysml::attr(unit = "s", default = 755.0)]
        pub powered_descent_time: Quantity<f64>,
        /// Source: Apollo 11 › Mission › Landing (line 171): "with 216 lb of usable fuel remaining" (converted to kg)
        #[sysml::attr(unit = "kg", default = 97.98)]
        pub landing_fuel_remaining: Quantity<f64>,
        /// Source: Apollo 11 (line 5): "collecting 21.5 kg (47.5 lb) of lunar material"
        #[sysml::attr(unit = "kg", default = 21.5)]
        pub lunar_sample_mass: Quantity<f64>,
    }

    /// Provenance: Apollo 13 › Flight of Apollo 13 › Accident (line 105)
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13 {
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): "The accident happened at 55:54:53" (55 h 54 min 53 s = 201293 s)
        #[sysml::attr(unit = "s", default = 201293.0)]
        pub accident_time: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): "Haise checked the status of the fuel cells and found that two of them were dead."
        #[sysml::attr(dimensionless, default = 2.0)]
        pub fuel_cells_lost: Quantity<f64>,
        /// Source: Apollo 13 › Investigation and response › Review board (line 157): "over the next 130 minutes, entirely depleting the SM's oxygen supply" (130 min = 7800 s)
        #[sysml::attr(unit = "s", default = 7800.0)]
        pub oxygen_depletion_time: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 113): "the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory."
        #[sysml::attr(unit = "s", default = 34.23)]
        pub dps_return_burn_time: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 113): "The burn, at 79:27:38.95, lasted four minutes and 23 seconds." (4 min 23 s = 263 s)
        #[sysml::attr(unit = "s", default = 263.0)]
        pub pc2_burn_time: Quantity<f64>,
        /// Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 113): "the crew of Apollo 13 was 400171 km from Earth" (converted to m)
        #[sysml::attr(unit = "m", default = 400171000.0)]
        pub max_distance_from_earth: Quantity<f64>,
        /// Source: Apollo 13 › Space vehicle (line 49): "Including the spacecraft, the rocket weighed in at 6501733 lb." (converted to kg)
        #[sysml::attr(unit = "kg", default = 2949136.5)]
        pub launch_mass: Quantity<f64>,
    }
}
