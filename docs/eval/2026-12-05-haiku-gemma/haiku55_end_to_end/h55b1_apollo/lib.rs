//! `H55b1Apollo` system model: Apollo 11 and Apollo 13 missions with their shared hardware
//! (Saturn V, CSM, Lunar Module, Apollo Guidance Computer). Sources: the scoped Apollo KB
//! (`apollo_11_13`). Non-SI source values are converted to SI; the original value is in each `///` line.
//!
//! Layered structure:
//! 1. `H55b1ApolloTypes`        - payload items, ports, interfaces.
//! 2. `H55b1ApolloRequirements` - requirements with document provenance.
//! 3. `H55b1ApolloSubsystems`   - reusable part definitions, abstract parents, abstract mission class, mission instances.
//! 4. `H55b1ApolloContext`      - ONE top-level context part composing the mission instances.

use sysml_dsl::prelude::*;

/// Layer 1 (`H55b1ApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55b1ApolloTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power flow carried from a service module power source to a load.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPowerFlow {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" (30 V DC bus)
        #[sysml::attr(default = 30.0, unit = "V")]
        pub voltage: Quantity<f64>,
    }

    /// Sequencing command issued by the Instrument Unit to stage functions.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct SequenceCommand {
        /// Command timing is not stated in the source.
        #[sysml::attr(unit = "s", tbd_value = "sequence command timing not stated in the source")]
        pub event_time: Quantity<f64>,
    }

    /// Output port carrying electrical power.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: ElectricalPowerFlow,
    }

    /// Output port carrying stage sequencing commands.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct SequencePort {
        #[sysml::out_item]
        pub command: SequenceCommand,
    }

    /// Electrical power link (service module power source to command module load).
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// Sequencing link (Instrument Unit to stage sequencing).
    #[sysml::interface]
    pub struct SequenceLink {
        #[sysml::end]
        pub source: SequencePort,
        #[sysml::end]
        pub sink: Conjugated<SequencePort>,
    }
}

/// Layer 2 (`H55b1ApolloRequirements`): requirements stated in the source, with provenance.
#[sysml::package(name = "H55b1ApolloRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Descent propulsion: the descent orbit shall have a pericynthion of 50000 ft (15240 m).
    #[sysml::requirement(id = "APOLLO-REQ-DPS-001")]
    #[sysml::rationale("Source: Descent propulsion system › Requirements (line 7): \"designed to transfer the vehicle, containing two crewmen, from a 60 nmi circular lunar parking orbit to an elliptical descent orbit with a pericynthion of 50000 ft\"")]
    #[sysml::require_constraint(measured_perilune_altitude <= max_pericynthion_altitude)]
    #[derive(Debug, Clone, Copy)]
    pub struct DpsPericynthionRequirement {
        /// Source: Descent propulsion system › Requirements (line 7): "with a pericynthion of 50000 ft" (50000 ft = 15240 m)
        #[sysml::attr(default = 15240.0, unit = "m")]
        pub max_pericynthion_altitude: Quantity<f64>,
        /// EVIDENCE: no default; a test or verification case supplies it.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_perilune_altitude: Quantity<f64>,
    }

    /// Service propulsion: spacecraft delta-v of 9200 ft/s (2804.16 m/s).
    #[sysml::requirement(id = "APOLLO-REQ-SPS-001")]
    #[sysml::rationale("Source: Apollo command and service module › Development history › Specifications (line 257): \"Spacecraft delta-v: 9200 ft/s\"")]
    #[sysml::require_constraint(measured_delta_v >= min_delta_v)]
    #[derive(Debug, Clone, Copy)]
    pub struct SpsDeltaVRequirement {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Spacecraft delta-v: 9200 ft/s" (9200 ft/s = 2804.16 m/s)
        #[sysml::attr(default = 2804.16, unit = "m/s")]
        pub min_delta_v: Quantity<f64>,
        /// EVIDENCE: no default; a test or verification case supplies it.
        #[sysml::attr(unit = "m/s", evidence)]
        pub measured_delta_v: Quantity<f64>,
    }

    /// Electrical power mission rule: all fuel cells operational before entering lunar orbit.
    #[sysml::requirement(id = "APOLLO-REQ-EPS-001")]
    #[sysml::rationale("Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"")]
    #[sysml::require_constraint(measured_operational_fuel_cell_count >= required_fuel_cell_count)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellMissionRuleRequirement {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" (all three required)
        #[sysml::attr(default = 3.0, dimensionless)]
        pub required_fuel_cell_count: f64,
        /// EVIDENCE: no default; a test or verification case supplies it.
        #[sysml::attr(dimensionless, evidence)]
        pub measured_operational_fuel_cell_count: f64,
    }
}

/// Layer 3 (`H55b1ApolloSubsystems`): reusable part definitions (`part def`), typed by layer-1 ports,
/// satisfying layer-2 requirements, plus the abstract mission class and its Apollo 11 / Apollo 13 instances.
#[sysml::package(name = "H55b1ApolloSubsystems")]
#[sysml::import("H55b1ApolloTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Abstract rocket engine class: thrust, specific impulse and mass are redefined by each engine from its own source.
    /// Provenance: Rocketdyne J-2 (line 5); Descent propulsion system (line 3); Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct RocketEngine {
        #[sysml::attr(unit = "N")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "s")]
        pub specific_impulse: Quantity<f64>,
        #[sysml::attr(unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Rocketdyne F-1 › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Source: Rocketdyne F-1 › Design (line 23): "generating 1500000 lbf of thrust" (1500000 lbf = 6.672e6 N)
        #[sysml::attr(default = 6.672e6, unit = "N")]
        pub thrust: Quantity<f64>,
    }

    /// Provenance: Rocketdyne J-2
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Source: Rocketdyne J-2 (line 5): "each engine producing 1033.1 kN of thrust in vacuum"
        #[sysml::attr(redefines = "thrust", default = 1.0331e6, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 5): "a specific impulse (Isp) of 421 isp in a vacuum"
        #[sysml::attr(redefines = "specificImpulse", default = 421.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Rocketdyne J-2 (line 5): "a mass of approximately 3942 lb" (3942 lb = 1788.1 kg)
        #[sysml::attr(redefines = "mass", default = 1788.1, unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct SpsEngine {
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (= 91188.5 N)
        #[sysml::attr(redefines = "thrust", default = 91188.5, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s"
        #[sysml::attr(redefines = "specificImpulse", default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Service Propulsion (SPS) engine mass: 6600 lb" (= 2993.7 kg)
        #[sysml::attr(redefines = "mass", default = 2993.7, unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Descent propulsion system (LM descent engine, LMDE)
    #[sysml::part]
    #[sysml::specializes(RocketEngine)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionEngine {
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS thrust: 10,125 lbf" (= 45038.2 N)
        #[sysml::attr(redefines = "thrust", default = 45038.2, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS specific impulse: 311 s"
        #[sysml::attr(redefines = "specificImpulse", default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Source: Descent propulsion system (line 3): "It weighed 394 lb" (= 178.7 kg)
        #[sysml::attr(redefines = "mass", default = 178.7, unit = "kg")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentPropulsionEngine {
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS thrust: 3,500 lbf" (= 15568.8 N)
        #[sysml::attr(default = 15568.8, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS specific impulse: 311 isp"
        #[sysml::attr(default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
    }

    /// Provenance: Apollo Guidance Computer (Block II)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory"
        #[sysml::attr(default = 2048.0, dimensionless)]
        pub erasable_memory_word_count: f64,
        /// Source: Apollo Guidance Computer (line 3): "36,864 words of read-only core rope memory"
        #[sysml::attr(default = 36864.0, dimensionless)]
        pub rope_memory_word_count: f64,
        /// Source: Apollo Guidance Computer (line 3): "Both had cycle times of 11.72 microseconds"
        #[sysml::attr(default = 11.72e-6, unit = "s")]
        pub cycle_time: Quantity<f64>,
        /// Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock"
        #[sysml::attr(default = 2.048e6, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
    }

    /// Abstract launch-vehicle stage class: burn time and masses are redefined by each stage.
    /// Provenance: Saturn V › Specifications (line 61)
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct LaunchVehicleStage {
        #[sysml::attr(unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(unit = "kg")]
        pub fueled_mass: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-IC first stage
    #[sysml::part]
    #[sysml::specializes(LaunchVehicleStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct S1cStage {
        #[sysml::part]
        pub f1_engine: F1Engine,
        /// Source: Saturn V › Specifications (line 61): "powered by five Rocketdyne F-1 engines arrayed in a quincunx"
        #[sysml::attr(default = 5.0, dimensionless)]
        pub f1_engine_count: f64,
        /// Source: Saturn V › Specifications (line 61): "The stage was 42 m tall"
        #[sysml::attr(default = 42.0, unit = "m")]
        pub height: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "It provided 7,500,000 lbf of thrust at sea level." (= 3.336e7 N)
        #[sysml::attr(default = 3.336e7, unit = "N")]
        pub sea_level_thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "had a burn time of approximately 150 seconds"
        #[sysml::attr(redefines = "burnTime", default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "had a dry mass of about 303000 lbs" (= 137438.4 kg)
        #[sysml::attr(redefines = "dryMass", default = 137438.4, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 61): "had a total mass of 4881000 lbs" (fully fueled; = 2213985.0 kg)
        #[sysml::attr(redefines = "fueledMass", default = 2213985.0, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-II second stage
    #[sysml::part]
    #[sysml::specializes(LaunchVehicleStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct S2Stage {
        #[sysml::part]
        pub j2_engine: J2Engine,
        #[sysml::port]
        pub sequence_in: Conjugated<SequencePort>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "it had five Rocketdyne J-2 engines"
        #[sysml::attr(default = 5.0, dimensionless)]
        pub j2_engine_count: f64,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "1000000 lbf of thrust in a vacuum" (= 4.448e6 N)
        #[sysml::attr(default = 4.448e6, unit = "N")]
        pub vacuum_thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds."
        #[sysml::attr(redefines = "burnTime", default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "had a dry mass of about 95000 lbs" (= 43091.3 kg)
        #[sysml::attr(redefines = "dryMass", default = 43091.3, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "it weighed 1037000 lbs" (fully fueled; = 470375.0 kg)
        #[sysml::attr(redefines = "fueledMass", default = 470375.0, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-IVB third stage
    #[sysml::part]
    #[sysml::specializes(LaunchVehicleStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct S4bStage {
        #[sysml::part]
        pub j2_engine: J2Engine,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "It had one Rocketdyne J-2 engine"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub j2_engine_count: f64,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "Its single J-2 engine produced 225000 lbf of thrust." (= 1.00085e6 N)
        #[sysml::attr(default = 1.00085e6, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "a burn time of 165 seconds the first burn"
        #[sysml::attr(redefines = "burnTime", default = 165.0, unit = "s")]
        pub first_burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "312 seconds for the second burn"
        #[sysml::attr(default = 312.0, unit = "s")]
        pub second_burn_time: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "had a dry mass of about 33600 lbs" (= 15240.7 kg)
        #[sysml::attr(redefines = "dryMass", default = 15240.7, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications › S-IVB third stage (line 107): "when fully fueled, weighed about 265600 lbs" (= 120474.1 kg)
        #[sysml::attr(redefines = "fueledMass", default = 120474.1, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
    }

    /// Provenance: Saturn V › Specifications › S-II second stage (LVDC in the Instrument Unit)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        /// Source: Saturn V › Specifications › S-II second stage (line 87): "The Launch Vehicle Digital Computer (LVDC) in the IU controls in-flight sequencing of stage functions"
        #[sysml::port]
        pub sequence_out: SequencePort,
    }

    /// Provenance: Saturn V › Specifications (line 59)
    #[sysml::part]
    #[sysml::connect(
        interface = SequenceLink,
        name = "iuToS2Sequence",
        from = instrument_unit.sequence_out,
        to = s2_stage.sequence_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVLaunchVehicle {
        #[sysml::part]
        pub s1c_stage: S1cStage,
        #[sysml::part]
        pub s2_stage: S2Stage,
        #[sysml::part]
        pub s4b_stage: S4bStage,
        #[sysml::part]
        pub instrument_unit: InstrumentUnit,
        /// Source: Saturn V › Specifications (line 59): "the Saturn V stood 363 ft tall" (= 110.64 m)
        #[sysml::attr(default = 110.64, unit = "m")]
        pub vehicle_height: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 59): "had a diameter of 33 ft at its base" (= 10.06 m)
        #[sysml::attr(default = 10.06, unit = "m")]
        pub base_diameter: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 59): "a low Earth orbit (LEO) payload capacity of about 140000 kg"
        #[sysml::attr(default = 140000.0, unit = "kg")]
        pub leo_payload_mass: Quantity<f64>,
        /// Source: Saturn V › Specifications (line 59): "could send about 43500 kg to the Moon"
        #[sysml::attr(default = 43500.0, unit = "kg")]
        pub lunar_payload_mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Electrical power system (line 237)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CryoOxygenTank {
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen" (= 147.9 kg)
        #[sysml::attr(default = 147.9, unit = "kg")]
        pub oxygen_mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part]
    #[sysml::satisfy(req = SpsDeltaVRequirement, id = "APOLLO-REQ-SPS-001")]
    #[sysml::satisfy(req = FuelCellMissionRuleRequirement, id = "APOLLO-REQ-EPS-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        #[sysml::part]
        pub sps_engine: SpsEngine,
        #[sysml::part]
        pub oxygen_tank: CryoOxygenTank,
        #[sysml::port]
        pub power_out: PowerPort,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells"
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: f64,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" (per cell)
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub fuel_cell_power: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub oxygen_tank_count: f64,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        /// Command module mass is not extracted into this model yet.
        #[sysml::attr(unit = "kg", tbd_value = "command module mass not yet extracted from the KB")]
        pub mass: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications (line 257)
    #[sysml::part]
    #[sysml::connect(
        interface = PowerLink,
        name = "serviceModuleToCommandModulePower",
        from = service_module.power_out,
        to = command_module.power_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloCsm {
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (= 24521.2 kg)
        #[sysml::attr(default = 24521.2, unit = "kg")]
        pub mass: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Length: 24.8 ft" (= 7.56 m)
        #[sysml::attr(default = 7.56, unit = "m")]
        pub length: Quantity<f64>,
        /// Source: Apollo command and service module › Development history › Specifications (line 257): "Diameter: 12.8 ft" (= 3.90 m)
        #[sysml::attr(default = 3.90, unit = "m")]
        pub diameter: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Descent stage (line 161)
    #[sysml::part]
    #[sysml::satisfy(req = DpsPericynthionRequirement, id = "APOLLO-REQ-DPS-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        #[sysml::part]
        pub dps_engine: DescentPropulsionEngine,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS propellant mass: 18,000 lb stored in four 67.3 ft3 propellant tanks" (propellant = 8164.7 kg)
        #[sysml::attr(default = 8164.7, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "stored in four 67.3 ft3 propellant tanks"
        #[sysml::attr(default = 4.0, dimensionless)]
        pub propellant_tank_count: f64,
        /// Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "Mass including propellant: 22,783 lb" (= 10334.2 kg)
        #[sysml::attr(default = 10334.2, unit = "kg")]
        pub mass_with_propellant: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage (line 95)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        #[sysml::part]
        pub aps_engine: AscentPropulsionEngine,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Crew: 2"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Sixteen × 100 lbf in four quads" (RCS thrusters)
        #[sysml::attr(default = 16.0, dimensionless)]
        pub rcs_thruster_count: f64,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS propellant mass: 5,187 lb" (= 2351.8 kg)
        #[sysml::attr(default = 2351.8, unit = "kg")]
        pub aps_propellant_mass: Quantity<f64>,
        /// Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Mass, gross: 10300 lb" (= 4672.0 kg)
        #[sysml::attr(default = 4672.0, unit = "kg")]
        pub gross_mass: Quantity<f64>,
    }

    /// Provenance: Apollo Lunar Module (line 3)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::part]
        pub descent_stage: DescentStage,
        #[sysml::part]
        pub ascent_stage: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Provenance: Apollo 11 (line 3) — abstract mission class sharing the Saturn V, CSM and LM hardware.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloMission {
        #[sysml::part]
        pub saturn_v: SaturnVLaunchVehicle,
        #[sysml::part]
        pub csm: ApolloCsm,
        #[sysml::part]
        pub lunar_module: LunarModule,
    }

    /// Provenance: Apollo 11 (line 3) — Apollo 11 mission instance.
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo11Mission {}

    /// Provenance: Apollo 13 › Flight of Apollo 13 › Accident (line 105) — Apollo 13 mission instance.
    #[sysml::part]
    #[sysml::specializes(ApolloMission)]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo13Mission {}
}

/// Layer 4 (`H55b1ApolloContext`): the single top-level context composing the two mission instances.
#[sysml::package(name = "H55b1ApolloContext")]
#[sysml::import("H55b1ApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Provenance: Apollo 11 (line 3); Apollo 13 › Flight of Apollo 13 › Accident (line 105)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct H55b1ApolloSystem {
        #[sysml::part]
        pub apollo_11: Apollo11Mission,
        #[sysml::part]
        pub apollo_13: Apollo13Mission,
    }
}

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules (in layer
/// order) into one `sysml_ir::Model`.
pub fn build_model() -> Model {
    let mut packages = sysml_std::std_packages();
    packages.extend([
        types::sysml_package(),
        requirements::sysml_package(),
        subsystems::sysml_package(),
        context::sysml_package(),
    ]);
    Model::new(packages)
}

#[cfg(test)]
mod tests {
    use super::*;
    use sysml_emit::{audit_model_with_stdlib, emit_model, lint_model};

    #[test]
    fn model_emits_and_audits_zero_errors_zero_warnings() {
        let model = build_model();
        let sysml = emit_model(&model);
        assert!(sysml.contains("package H55b1ApolloContext"));

        let audit = audit_model_with_stdlib("h55b1_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55b1_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55b1_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn requirements_are_satisfied_by_realizing_parts() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("satisfy requirement"));
        assert!(sysml.contains("APOLLO-REQ-DPS-001"));
        assert!(sysml.contains("APOLLO-REQ-SPS-001"));
        assert!(sysml.contains("APOLLO-REQ-EPS-001"));
    }
}
