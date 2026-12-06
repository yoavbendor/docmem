/// STEP 3 of 4 — Layer 3 (`H55d1ApolloSubsystems`): reusable hardware definitions and the two mission parts.
#[sysml::package(name = "H55d1ApolloSubsystems", require_source)]
#[sysml::import("H55d1ApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Rocketdyne F-1 engine; five per S-IC stage.
    /// Provenance: Saturn V › Specifications › S-IC first stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        #[sysml::attr(unit = "N", tbd_value = "per-engine thrust not stated in sources (only stage thrust)")]
        pub thrust: Quantity<f64>,
    }

    /// Rocketdyne J-2 engine; five on S-II, one on S-IVB.
    /// Provenance: Saturn V › Specifications › S-II second stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        #[sysml::attr(unit = "N", tbd_value = "per-engine thrust not stated in sources (only stage thrust)")]
        pub thrust: Quantity<f64>,
    }

    /// Common launch-vehicle stage shape: thrust, dry mass, burn time and geometry.
    /// Provenance: Saturn V › Specifications
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct LaunchStage {
        #[sysml::attr(unit = "N", tbd_value = "thrust is set on each concrete stage")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "kg", tbd_value = "dry mass is set on each concrete stage")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(unit = "s", tbd_value = "burn time is set on each concrete stage")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "height is set on each concrete stage")]
        pub height: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "diameter is set on each concrete stage")]
        pub diameter: Quantity<f64>,
    }

    /// S-IC first stage (Boeing); five F-1 engines in a quincunx.
    /// Provenance: Saturn V › Specifications › S-IC first stage
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        #[sysml::part(mult = "5")]
        pub f1_engine: [F1Engine; 5],
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "It provided 7,500,000 lbf of thrust at sea level." (7,500,000 lbf converted to N)
        #[sysml::attr(redefines = "thrust", unit = "N", default = 33361662.0)]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The S-IC had a dry mass of about 303000 lbs." (303000 lb converted to kg)
        #[sysml::attr(redefines = "dryMass", unit = "kg", default = 137438.5)]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The S-IC had a burn time of approximately 150 seconds."
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 150.0)]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The stage was 42 m tall and 33 ft in diameter."
        #[sysml::attr(redefines = "height", unit = "m", default = 42.0)]
        pub height: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IC first stage (line 67): "The stage was 42 m tall and 33 ft in diameter." (33 ft converted to m)
        #[sysml::attr(redefines = "diameter", unit = "m", default = 10.0584)]
        pub diameter: Quantity<f64>,
    }

    /// S-II second stage (North American Aviation); five J-2 engines.
    /// Provenance: Saturn V › Specifications › S-II second stage
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        #[sysml::part(mult = "5")]
        pub j2_engine: [J2Engine; 5],
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "1000000 lbf of thrust in a vacuum" (converted to N)
        #[sysml::attr(redefines = "thrust", unit = "N", default = 4448222.0)]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (converted to kg)
        #[sysml::attr(redefines = "dryMass", unit = "kg", default = 43091.3)]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", unit = "s", default = 395.0)]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II was 81 ft 7 in tall with a diameter of 33 ft" (converted to m)
        #[sysml::attr(redefines = "height", unit = "m", default = 24.8666)]
        pub height: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II was 81 ft 7 in tall with a diameter of 33 ft" (converted to m)
        #[sysml::attr(redefines = "diameter", unit = "m", default = 10.0584)]
        pub diameter: Quantity<f64>,
    }

    /// S-IVB third stage (single J-2, restarted for trans-lunar injection).
    /// Provenance: Saturn V › Mission profile › S-IVB sequence
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        #[sysml::part(mult = "1")]
        pub j2_engine: [J2Engine; 1],
        /// Source: Saturn V › Mission profile › S-IVB sequence (line 171): "The third stage burned for about 2.5 minutes until first cutoff" (2.5 min converted to s)
        #[sysml::attr(unit = "s", default = 150.0)]
        pub burn_time: Quantity<f64>,
    }

    /// Instrument Unit; carries the Launch Vehicle Digital Computer (LVDC).
    /// Provenance: Apollo 11 › Mission › Launch and flight to lunar orbit
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {}

    /// Saturn V launch vehicle: three stages plus the Instrument Unit.
    /// Provenance: Saturn V › Specifications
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
        pub instrument_unit: InstrumentUnit,
        /// Source: Saturn V › Specifications (line 61): "the Saturn V stood 363 ft tall" (converted to m)
        #[sysml::attr(unit = "m", default = 110.6424)]
        pub height: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "with a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(unit = "kg", default = 140000.0)]
        pub leo_payload: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "could send about 43500 kg to the Moon"
        #[sysml::attr(unit = "kg", default = 43500.0)]
        pub lunar_payload: Quantity<f64>,
    }

    /// Common bipropellant engine shape: command in, status out, specific impulse.
    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct BipropellantEngine {
        #[sysml::attr(unit = "s", tbd_value = "specific impulse is set on each concrete engine")]
        pub specific_impulse: Quantity<f64>,
    }

    /// SPS engine (AJ10-137); main engine of the service module.
    /// Provenance: Apollo command and service module › Development history › Service propulsion system
    #[sysml::part]
    #[sysml::specializes(BipropellantEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct SpsEngine {
        #[sysml::port]
        pub cmd_in: Conjugated<EngineCommandPort>,
        #[sysml::port]
        pub status_out: EngineStatusPort,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (converted to N)
        #[sysml::attr(unit = "N", default = 91188.5)]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(redefines = "specificImpulse", unit = "s", default = 314.0)]
        pub specific_impulse: Quantity<f64>,
    }

    /// Electrical power fuel cell; three per CSM.
    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCell {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "W", default = 1400.0)]
        pub power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(unit = "V", default = 30.0)]
        pub voltage: Quantity<f64>,
    }

    /// Liquid oxygen tank; two per CSM as flown on Apollo 11 and Apollo 13 at launch.
    /// Provenance: Apollo command and service module › Development history › Electrical power system
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (converted to kg)
        #[sysml::attr(unit = "kg", default = 147.87)]
        pub oxygen_mass: Quantity<f64>,
    }

    /// Apollo Guidance Computer; one in the CSM and one in the LM (shared definition).
    /// Provenance: Apollo Guidance Computer › Operation
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        #[sysml::port]
        pub cmd_out: EngineCommandPort,
        #[sysml::port]
        pub status_in: Conjugated<EngineStatusPort>,
        /// Source: Apollo Guidance Computer (line 3): "a 2.048 MHz crystal clock" (converted to Hz)
        #[sysml::attr(unit = "Hz", default = 2048000.0)]
        pub clock_frequency: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory and 36,864 words of read-only core rope memory."
        #[sysml::attr(dimensionless, default = 2048.0)]
        pub erasable_words: f64,
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory and 36,864 words of read-only core rope memory."
        #[sysml::attr(dimensionless, default = 36864.0)]
        pub rope_words: f64,
    }

    /// Command and Service Module (CSM): SPS, electrical power and oxygen, with the AGC.
    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[sysml::satisfy(req = FuelCellMissionRule, id = "REQ-APO-001")]
    #[sysml::connect(interface = EngineCommandLink, name = "agcToSps", from = agc.cmd_out, to = sps.cmd_in)]
    #[sysml::connect(interface = EngineStatusLink, name = "spsToAgc", from = sps.status_out, to = agc.status_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::part]
        pub sps: SpsEngine,
        #[sysml::part(mult = "3")]
        pub fuel_cell: [FuelCell; 3],
        #[sysml::part(mult = "2")]
        pub oxygen_tank: [OxygenTank; 2],
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Length: 24.8 ft" (converted to m)
        #[sysml::attr(unit = "m", default = 7.5590)]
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

    /// Descent propulsion system (DPS), the LM descent engine (LMDE).
    /// Provenance: Descent propulsion system
    #[sysml::part]
    #[sysml::specializes(BipropellantEngine)]
    #[sysml::satisfy(req = DpsThrottleRange, id = "REQ-APO-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        #[sysml::port]
        pub cmd_in: Conjugated<EngineCommandPort>,
        #[sysml::port]
        pub status_out: EngineStatusPort,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (converted to N)
        #[sysml::attr(unit = "N", default = 45038.2)]
        pub max_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 8164.7)]
        pub propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s"
        #[sysml::attr(redefines = "specificImpulse", unit = "s", default = 311.0)]
        pub specific_impulse: Quantity<f64>,
    }

    /// LM ascent stage: crew cabin, ascent propulsion system (APS) and return payload.
    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub crew: f64,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (converted to N)
        #[sysml::attr(unit = "N", default = 15568.8)]
        pub aps_thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (converted to kg)
        #[sysml::attr(unit = "kg", default = 2352.8)]
        pub aps_propellant_mass: Quantity<f64>,
    }

    /// Lunar Module (LM): descent propulsion, ascent stage and the LM guidance computer.
    /// Provenance: Apollo Lunar Module › Specifications
    #[sysml::part]
    #[sysml::connect(interface = EngineCommandLink, name = "agcToDps", from = agc.cmd_out, to = dps.cmd_in)]
    #[sysml::connect(interface = EngineStatusLink, name = "dpsToAgc", from = dps.status_out, to = agc.status_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
        #[sysml::part]
        pub ascent_stage: AscentStage,
    }

    /// Abstract mission: the shared Saturn V, CSM, LM and AGC usages that each mission reuses.
    /// Provenance: Apollo 11 › Mission; Apollo 13 › Flight of Apollo 13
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

    /// Apollo 11 mission (Saturn V AS-506, July 1969 lunar landing).
    /// Provenance: Apollo 11 › Mission
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11 {
        /// Source: Apollo 11 › Mission › Landing (line 171): "with 216 lb of usable fuel remaining" (converted to kg)
        #[sysml::attr(unit = "kg", default = 97.98)]
        pub propellant_at_landing: Quantity<f64>,
        /// Source: Apollo 11 › Mission › Landing (line 171): "about 12 minutes and 35 seconds after the start of its powered descent" (converted to s)
        #[sysml::attr(unit = "s", default = 755.0)]
        pub powered_descent_duration: Quantity<f64>,
    }

    /// Apollo 13 mission (oxygen tank failure in the service module).
    /// Provenance: Apollo 13 › Flight of Apollo 13 › Accident
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13 {
        /// Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): "The accident happened at 55:54:53" (mission elapsed time converted to s)
        #[sysml::attr(unit = "s", default = 201293.0)]
        pub accident_elapsed_time: Quantity<f64>,
    }
}
