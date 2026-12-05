//! `Apollo1113` system model: the Apollo 11 and Apollo 13 missions and their shared hardware
//! (Saturn V, command and service module, Lunar Module, Apollo Guidance Computer).
//!
//! Layered structure:
//! 1. `Apollo1113Types`        - payload items, ports, interfaces (the "arrows").
//! 2. `Apollo1113Requirements` - requirements with document provenance.
//! 3. `Apollo1113Subsystems`   - reusable part definitions (the "boxes").
//! 4. `Apollo1113Context`      - ONE top-level context part composing the vehicles.
//!
//! Every value is taken from the `apollo_11_13` knowledge base. Imperial values are converted
//! to SI and the original value is written in the doc comment. Gaps are TBDs, not guesses.

use sysml_dsl::prelude::*;

/// Layer 1 (`Apollo1113Types`): payloads, ports and interfaces.
#[sysml::package(name = "Apollo1113Types")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power flow from a fuel cell into the service module power distribution.
    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerFlow {
        /// Fuel cell output is 30 V DC ("three 1.4 kW 30 V DC fuel cells").
        #[sysml::attr(default = 30.0, unit = "V")]
        pub voltage: Quantity<f64>,
    }

    /// Directed electrical power output port.
    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerOutPort {
        #[sysml::out_item]
        pub flow: PowerFlow,
    }

    /// Typed power interface from a fuel cell to the service module power distribution.
    /// Provenance: Apollo 13 › Flight of Apollo 13 › Accident
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerOutPort,
        #[sysml::end]
        pub sink: Conjugated<PowerOutPort>,
    }

    /// Generic mechanical, fluid or data attachment point. The sources name these links but not
    /// their protocol, so they are connected through a TBD channel with a written reason.
    /// Provenance: Saturn V › Specifications; Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct LinkPort {}
}

/// Layer 2 (`Apollo1113Requirements`): requirements stated in the sources.
#[sysml::package(name = "Apollo1113Requirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// The first stage shall develop at least the sea-level thrust stated for the S-IC.
    /// Source: "It provided 7,500,000 lbf of thrust at sea level" (7,500,000 lbf = 3.3362e7 N).
    #[sysml::requirement(id = "REQ-SAT-001")]
    #[sysml::rationale("Source: Saturn V › Specifications › S-IC first stage")]
    #[sysml::require_constraint(min_sea_level_thrust <= measured_sea_level_thrust)]
    #[derive(Debug, Clone, Copy)]
    pub struct SicSeaLevelThrustReq {
        /// Limit stated in the source (7,500,000 lbf).
        #[sysml::attr(default = 33361662.0, unit = "N")]
        pub min_sea_level_thrust: Quantity<f64>,
        /// Measured value: supplied by a test or verification case, no default.
        #[sysml::attr(unit = "N", evidence)]
        pub measured_sea_level_thrust: Quantity<f64>,
    }

    /// Lunar orbit entry requires every fuel cell of the service module to be operational.
    /// Source: "Mission rules forbade entering lunar orbit unless all fuel cells were operational."
    #[sysml::requirement(id = "REQ-CSM-001")]
    #[sysml::rationale(
        "Source: Apollo 13 › Flight of Apollo 13 › Accident; Apollo command and service module › Development history › Specifications"
    )]
    #[sysml::require_constraint(min_operational_fuel_cell_count <= operational_fuel_cell_count)]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellsOperationalReq {
        /// The service module carries three fuel cells, all of which must be operational.
        #[sysml::attr(default = 3.0, dimensionless)]
        pub min_operational_fuel_cell_count: Quantity<f64>,
        /// Measured number of operational fuel cells: evidence, no default.
        #[sysml::attr(dimensionless, evidence)]
        pub operational_fuel_cell_count: Quantity<f64>,
    }

    /// Oxygen tank operation below 50 % of tank capacity is avoided after the accident.
    /// Source: "a third oxygen tank was added to obviate operation below 50% tank capacity".
    #[sysml::requirement(id = "REQ-CSM-002")]
    #[sysml::rationale("Source: Apollo command and service module › Development history › Electrical power system")]
    #[sysml::require_constraint(min_tank_fill_fraction <= tank_fill_fraction)]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTankFillReq {
        /// Lower bound on tank fill, as a fraction of capacity (50 %).
        #[sysml::attr(default = 0.5, dimensionless)]
        pub min_tank_fill_fraction: Quantity<f64>,
        /// Measured tank fill fraction: evidence, no default.
        #[sysml::attr(dimensionless, evidence)]
        pub tank_fill_fraction: Quantity<f64>,
    }
}

/// Layer 3 (`Apollo1113Subsystems`): reusable part definitions for the boxes in the model.
#[sysml::package(name = "Apollo1113Subsystems")]
#[sysml::import("Apollo1113Types::*")]
#[sysml::import("SI::*")]
#[sysml::import("ScalarValues::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Rocketdyne F-1 liquid-fuel engine used on the S-IC first stage.
    /// Provenance: Rocketdyne F-1 › Design
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Thrust of one engine: "generating 1500000 lbf of thrust" (1.5e6 lbf = 6.6723e6 N).
        #[sysml::attr(default = 6672332.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Nozzle expansion ratio increased "from 10:1 to 16:1".
        #[sysml::attr(default = 16.0, dimensionless)]
        pub expansion_ratio: Quantity<f64>,
        /// Engine mass is not stated in the consulted passages.
        #[sysml::attr(unit = "kg", tbd_value = "F-1 engine mass not stated in the consulted source passages")]
        pub mass: Quantity<f64>,
    }

    /// Rocketdyne J-2 liquid-hydrogen engine used on the S-II and S-IVB stages.
    /// Provenance: Rocketdyne J-2 › Engine operation › Flight mainstage operation
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        /// Upper end of the mainstage thrust range: 225000 lbf = 1.0008e6 N.
        #[sysml::attr(default = 1000850.0, unit = "N")]
        pub max_thrust: Quantity<f64>,
        /// Lower end of the mainstage thrust range: 175000 lbf = 7.7844e5 N.
        #[sysml::attr(default = 778439.0, unit = "N")]
        pub min_mainstage_thrust: Quantity<f64>,
    }

    /// Abstract Saturn V element: anything stacked in the launch vehicle.
    /// Provenance: Saturn V › Specifications
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVElement {
        #[sysml::attr(unit = "m")]
        pub height: Quantity<f64>,
        #[sysml::attr(unit = "m")]
        pub diameter: Quantity<f64>,
        #[sysml::port]
        pub attach: LinkPort,
    }

    /// Abstract Saturn V stage: a propelled stack element with engines and mass.
    /// Provenance: Saturn V › Specifications
    #[sysml::part(abstract)]
    #[sysml::specializes(SaturnVElement)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVStage {
        #[sysml::attr(dimensionless)]
        pub engine_count: Quantity<f64>,
        #[sysml::attr(unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(unit = "kg")]
        pub total_mass: Quantity<f64>,
    }

    /// First stage of the Saturn V, built by Boeing. Carries five F-1 engines.
    /// Provenance: Saturn V › Specifications › S-IC first stage
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[sysml::satisfy(req = SicSeaLevelThrustReq, id = "REQ-SAT-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct SicStage {
        /// Five F-1 engines arranged in a quincunx.
        #[sysml::attr(redefines = "engineCount", default = 5.0, dimensionless)]
        pub engine_count: Quantity<f64>,
        /// Stage height: 42 m.
        #[sysml::attr(redefines = "height", default = 42.0, unit = "m")]
        pub height: Quantity<f64>,
        /// Stage diameter: 33 ft = 10.0584 m.
        #[sysml::attr(redefines = "diameter", default = 10.0584, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Dry mass: about 303000 lb = 1.3744e5 kg.
        #[sysml::attr(redefines = "dryMass", default = 137438.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Fully fueled mass: 4881000 lb = 2.2140e6 kg.
        #[sysml::attr(redefines = "totalMass", default = 2213984.0, unit = "kg")]
        pub total_mass: Quantity<f64>,
        /// Sea-level thrust of the stage: 7,500,000 lbf = 3.3362e7 N.
        #[sysml::attr(default = 33361662.0, unit = "N")]
        pub sea_level_thrust: Quantity<f64>,
        /// Burn time: approximately 150 s.
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Five F-1 engines, modeled as one engine definition used with `engine_count`.
        #[sysml::part]
        pub engine: F1Engine,
        #[sysml::port(redefines)]
        pub attach: LinkPort,
    }

    /// Second stage of the Saturn V, built by North American Aviation. Five J-2 engines.
    /// Provenance: Saturn V › Specifications › S-II second stage
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SiiStage {
        /// Five J-2 engines.
        #[sysml::attr(redefines = "engineCount", default = 5.0, dimensionless)]
        pub engine_count: Quantity<f64>,
        /// Stage height: 81 ft 7 in = 24.867 m.
        #[sysml::attr(redefines = "height", default = 24.867, unit = "m")]
        pub height: Quantity<f64>,
        /// Stage diameter: 33 ft = 10.0584 m.
        #[sysml::attr(redefines = "diameter", default = 10.0584, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Dry mass: about 95000 lb = 4.3091e4 kg.
        #[sysml::attr(redefines = "dryMass", default = 43091.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Fully fueled weight: 1037000 lb = 4.7038e5 kg.
        #[sysml::attr(redefines = "totalMass", default = 470375.0, unit = "kg")]
        pub total_mass: Quantity<f64>,
        /// Vacuum thrust of the stage: 1,000,000 lbf = 4.4482e6 N.
        #[sysml::attr(default = 4448222.0, unit = "N")]
        pub vacuum_thrust: Quantity<f64>,
        /// Burn time: 395 s.
        #[sysml::attr(default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::part]
        pub engine: J2Engine,
        #[sysml::port(redefines)]
        pub attach: LinkPort,
    }

    /// Third stage of the Saturn V, built by Douglas Aircraft. One J-2 engine.
    /// Provenance: Saturn V › Specifications › S-IVB third stage
    #[sysml::part]
    #[sysml::specializes(SaturnVStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SivbStage {
        /// One J-2 engine.
        #[sysml::attr(redefines = "engineCount", default = 1.0, dimensionless)]
        pub engine_count: Quantity<f64>,
        /// Stage height: 58 ft 7 in = 17.856 m.
        #[sysml::attr(redefines = "height", default = 17.856, unit = "m")]
        pub height: Quantity<f64>,
        /// Stage diameter: 21 ft 8 in = 6.604 m.
        #[sysml::attr(redefines = "diameter", default = 6.604, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Dry mass: about 33600 lb = 1.5241e4 kg.
        #[sysml::attr(redefines = "dryMass", default = 15241.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Fully fueled weight: about 265600 lb = 1.2047e5 kg.
        #[sysml::attr(redefines = "totalMass", default = 120474.0, unit = "kg")]
        pub total_mass: Quantity<f64>,
        /// Engine thrust: 225000 lbf = 1.0008e6 N.
        #[sysml::attr(default = 1000850.0, unit = "N")]
        pub engine_thrust: Quantity<f64>,
        /// First burn: 165 s.
        #[sysml::attr(default = 165.0, unit = "s")]
        pub first_burn_time: Quantity<f64>,
        /// Second burn: 312 s.
        #[sysml::attr(default = 312.0, unit = "s")]
        pub second_burn_time: Quantity<f64>,
        #[sysml::part]
        pub engine: J2Engine,
        #[sysml::port(redefines)]
        pub attach: LinkPort,
    }

    /// Saturn V instrument unit on top of the S-IVB: guidance, navigation and control equipment.
    /// Provenance: Saturn V › Specifications › Instrument unit
    #[sysml::part]
    #[sysml::specializes(SaturnVElement)]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        /// Height: 36 in = 0.9144 m.
        #[sysml::attr(redefines = "height", default = 0.9144, unit = "m")]
        pub height: Quantity<f64>,
        /// Diameter: 260 in = 6.604 m.
        #[sysml::attr(redefines = "diameter", default = 6.604, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Weight: "around 4500 lb" (approximate) = 2041 kg.
        #[sysml::attr(default = 2041.0, unit = "kg")]
        pub mass: Quantity<f64>,
        #[sysml::port(redefines)]
        pub attach: LinkPort,
    }

    /// Saturn V launch vehicle: three stages and the instrument unit, with the Apollo spacecraft
    /// carried on top.
    /// Provenance: Saturn V › Specifications
    #[sysml::part]
    #[sysml::specializes(SaturnVElement)]
    #[sysml::connect(tbd = "stage attachment protocol not given in the source; stacking only", name = "sicToSii", from = sic.attach, to = sii.attach)]
    #[sysml::connect(tbd = "stage attachment protocol not given in the source; stacking only", name = "siiToSivb", from = sii.attach, to = sivb.attach)]
    #[sysml::connect(tbd = "instrument unit attachment protocol not given in the source; stacking only", name = "sivbToIu", from = sivb.attach, to = iu.attach)]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVLaunchVehicle {
        /// Overall height with the Apollo spacecraft: 363 ft = 110.64 m.
        #[sysml::attr(redefines = "height", default = 110.64, unit = "m")]
        pub height: Quantity<f64>,
        /// Diameter at the base, ignoring the fins: 33 ft = 10.0584 m.
        #[sysml::attr(redefines = "diameter", default = 10.0584, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Low Earth orbit payload: about 140000 kg.
        #[sysml::attr(default = 140000.0, unit = "kg")]
        pub leo_payload_mass: Quantity<f64>,
        /// Payload sent toward the Moon: about 43500 kg.
        #[sysml::attr(default = 43500.0, unit = "kg")]
        pub lunar_payload_mass: Quantity<f64>,
        /// Fully fueled mass is given only as a range, 6,221,823 to 6,537,238 lb, so no single value.
        #[sysml::attr(
            unit = "kg",
            tbd_value = "source gives a range (6,221,823 to 6,537,238 lb, about 2.82e6 to 2.97e6 kg), not one value"
        )]
        pub total_mass: Quantity<f64>,
        #[sysml::part]
        pub sic: SicStage,
        #[sysml::part]
        pub sii: SiiStage,
        #[sysml::part]
        pub sivb: SivbStage,
        #[sysml::part]
        pub iu: InstrumentUnit,
        #[sysml::port]
        pub csm_mount: LinkPort,
    }

    /// Abstract propulsion unit: thrust, specific impulse and propellant of a propulsion system.
    /// Provenance: Apollo Lunar Module › Specifications; Apollo command and service module › Development history › Specifications
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct PropulsionUnit {
        #[sysml::attr(unit = "N")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(unit = "s")]
        pub specific_impulse: Quantity<f64>,
        #[sysml::attr(unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Service propulsion system of the command and service module (AJ10-137 engine).
    /// Provenance: Apollo command and service module › Development history › Service propulsion system
    #[sysml::part]
    #[sysml::specializes(PropulsionUnit)]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionSystem {
        /// Engine thrust: 20500 lbf = 9.1189e4 N.
        #[sysml::attr(redefines = "thrust", default = 91189.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Specific impulse: 314 s.
        #[sysml::attr(redefines = "specificImpulse", default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// SPS engine mass: 6600 lb = 2994 kg.
        #[sysml::attr(default = 2994.0, unit = "kg")]
        pub engine_mass: Quantity<f64>,
        /// Propellant: 40590 lb = 1.8411e4 kg.
        #[sysml::attr(redefines = "propellantMass", default = 18411.0, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Electrical power system of the service module: three fuel cells that combine hydrogen and
    /// oxygen to produce electrical power.
    /// Provenance: Apollo command and service module › Development history › Electrical power system
    #[sysml::part]
    #[sysml::satisfy(req = FuelCellsOperationalReq, id = "REQ-CSM-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricalPowerSystem {
        /// Three fuel cells.
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: Quantity<f64>,
        /// Each fuel cell weighs 245 lb = 111.1 kg.
        #[sysml::attr(default = 111.1, unit = "kg")]
        pub fuel_cell_mass: Quantity<f64>,
        /// Each fuel cell is 44 in tall = 1.1176 m.
        #[sysml::attr(default = 1.1176, unit = "m")]
        pub fuel_cell_height: Quantity<f64>,
        /// Each fuel cell is 1.4 kW.
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub fuel_cell_power: Quantity<f64>,
        #[sysml::port]
        pub power_out: PowerOutPort,
        #[sysml::port]
        pub o2_in: LinkPort,
    }

    /// Cryogenic oxygen tanks that feed the service module fuel cells (and the environmental control).
    /// Provenance: Apollo command and service module › Development history › Electrical power system
    #[sysml::part]
    #[sysml::satisfy(req = OxygenTankFillReq, id = "REQ-CSM-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct OxygenTanks {
        /// Two spherical liquid oxygen tanks as stated in the source.
        #[sysml::attr(default = 2.0, dimensionless)]
        pub tank_count: Quantity<f64>,
        /// Each tank is 26 in in diameter = 0.6604 m.
        #[sysml::attr(default = 0.6604, unit = "m")]
        pub tank_diameter: Quantity<f64>,
        /// Each tank holds 326 lb of liquid oxygen = 147.9 kg.
        #[sysml::attr(default = 147.9, unit = "kg")]
        pub oxygen_mass_per_tank: Quantity<f64>,
        #[sysml::port]
        pub feed: LinkPort,
    }

    /// Service module electric power distribution. The source names two such systems.
    /// Provenance: Apollo 13 › Flight of Apollo 13 › Accident
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CsmPowerBus {
        /// Two electric power distribution systems (Main Bus A and Main Bus B).
        #[sysml::attr(default = 2.0, dimensionless)]
        pub distribution_system_count: Quantity<f64>,
        #[sysml::port]
        pub power_in: Conjugated<PowerOutPort>,
    }

    /// Apollo guidance computer: 16-bit words, core rope and erasable core memory, 2.048 MHz clock.
    /// Block II version (used on crewed flights). The same computer is carried in the command
    /// module and in the Lunar Module.
    /// Provenance: Apollo Guidance Computer › Design › Memory
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// 16-bit word length (15 data bits plus one parity bit).
        #[sysml::attr(default = 16.0, dimensionless)]
        pub word_length_count: Quantity<f64>,
        /// Erasable core memory: 2,048 words.
        #[sysml::attr(default = 2048.0, dimensionless)]
        pub erasable_word_count: Quantity<f64>,
        /// Read-only core rope memory: 36,864 words.
        #[sysml::attr(default = 36864.0, dimensionless)]
        pub rope_word_count: Quantity<f64>,
        /// Timing reference: 2.048 MHz crystal clock.
        #[sysml::attr(default = 2048000.0, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
        /// Block II used about 2,800 integrated circuits.
        #[sysml::attr(default = 2800.0, dimensionless)]
        pub integrated_circuit_count: Quantity<f64>,
        /// Size: around 1 cubic foot = 0.0283 m^3 (approximate).
        #[sysml::attr(default = 0.0283, unit = "m^3")]
        pub volume: Quantity<f64>,
    }

    /// Command and service module: the Apollo spacecraft crewed for the lunar missions.
    /// Provenance: Apollo command and service module › Development history › Specifications
    #[sysml::part]
    #[sysml::connect(
        interface = PowerLink,
        name = "fuelCellsToBus",
        from = electrical.power_out,
        to = bus.power_in
    )]
    #[sysml::connect(
        tbd = "oxygen feed protocol and pressure not given in the source",
        name = "o2TanksToFuelCells",
        from = tanks.feed,
        to = electrical.o2_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        /// Length: 24.8 ft = 7.559 m.
        #[sysml::attr(default = 7.559, unit = "m")]
        pub length: Quantity<f64>,
        /// Diameter: 12.8 ft = 3.9014 m.
        #[sysml::attr(default = 3.9014, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Mass: 54060 lb = 2.4521e4 kg.
        #[sysml::attr(default = 24521.0, unit = "kg")]
        pub mass: Quantity<f64>,
        /// Spacecraft delta-v: 9200 ft/s = 2804 m/s.
        #[sysml::attr(default = 2804.0, unit = "m/s")]
        pub spacecraft_delta_v: Quantity<f64>,
        #[sysml::part]
        pub sps: ServicePropulsionSystem,
        #[sysml::part]
        pub electrical: ElectricalPowerSystem,
        #[sysml::part]
        pub tanks: OxygenTanks,
        #[sysml::part]
        pub bus: CsmPowerBus,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::port]
        pub stack_attach: LinkPort,
        #[sysml::port]
        pub docking: LinkPort,
    }

    /// Descent propulsion system: throttleable engine (TRW LM descent engine) with four
    /// hypergolic propellant tanks.
    /// Provenance: Apollo Lunar Module › Specifications › Descent stage
    #[sysml::part]
    #[sysml::specializes(PropulsionUnit)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// Thrust: 10125 lbf = 4.5038e4 N.
        #[sysml::attr(redefines = "thrust", default = 45038.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Throttle can go down to 10 % of full thrust.
        #[sysml::attr(default = 0.1, dimensionless)]
        pub throttle_min_ratio: Quantity<f64>,
        /// Throttle can go up to 60 % of full thrust.
        #[sysml::attr(default = 0.6, dimensionless)]
        pub throttle_max_ratio: Quantity<f64>,
        /// Specific impulse: 311 s.
        #[sysml::attr(redefines = "specificImpulse", default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// Propellant: 18000 lb = 8165 kg in four tanks.
        #[sysml::attr(redefines = "propellantMass", default = 8165.0, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        /// Four propellant tanks.
        #[sysml::attr(default = 4.0, dimensionless)]
        pub tank_count: Quantity<f64>,
    }

    /// Lunar Module descent stage: landing gear, descent propulsion and the launch pad for the
    /// ascent stage.
    /// Provenance: Apollo Lunar Module › Specifications › Descent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentStage {
        /// Mass including propellant: 22,783 lb = 1.0334e4 kg.
        #[sysml::attr(default = 10334.0, unit = "kg")]
        pub mass_with_propellant: Quantity<f64>,
        /// Four folding landing gear legs.
        #[sysml::attr(default = 4.0, dimensionless)]
        pub landing_leg_count: Quantity<f64>,
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
        #[sysml::port]
        pub stage_link: LinkPort,
    }

    /// Ascent propulsion system: LM ascent engine with two hypergolic propellant tanks.
    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::part]
    #[sysml::specializes(PropulsionUnit)]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentPropulsionSystem {
        /// APS thrust: 3500 lbf = 1.5569e4 N.
        #[sysml::attr(redefines = "thrust", default = 15569.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// APS specific impulse: 311 s.
        #[sysml::attr(redefines = "specificImpulse", default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// APS propellant: 5187 lb = 2353 kg.
        #[sysml::attr(redefines = "propellantMass", default = 2353.0, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Lunar Module ascent stage: crew cabin, ascent propulsion, and reaction control thrusters.
    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentStage {
        /// Gross mass: 10300 lb = 4672 kg.
        #[sysml::attr(default = 4672.0, unit = "kg")]
        pub gross_mass: Quantity<f64>,
        /// Dry mass: 4740 lb = 2150 kg.
        #[sysml::attr(default = 2150.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Sixteen RCS thrusters in four quads.
        #[sysml::attr(default = 16.0, dimensionless)]
        pub rcs_thruster_count: Quantity<f64>,
        /// Each RCS thruster: 100 lbf = 444.8 N.
        #[sysml::attr(default = 444.8, unit = "N")]
        pub rcs_thrust_each: Quantity<f64>,
        #[sysml::part]
        pub aps: AscentPropulsionSystem,
        #[sysml::port]
        pub stage_link: LinkPort,
        #[sysml::port]
        pub docking: LinkPort,
    }

    /// Apollo Lunar Module: descent stage and ascent stage, crewed by two.
    /// Provenance: Apollo Lunar Module › Specifications
    #[sysml::part]
    #[sysml::connect(
        tbd = "ascent stage rests on the descent stage launch pad; interface not detailed in the source",
        name = "ascentOnDescent",
        from = descent.stage_link,
        to = ascent.stage_link
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        /// Crew of two.
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: Quantity<f64>,
        #[sysml::part]
        pub descent: DescentStage,
        #[sysml::part]
        pub ascent: AscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
        #[sysml::port]
        pub docking: LinkPort,
    }
}

/// Layer 4 (`Apollo1113Context`): the single top-level context composing the vehicles.
#[sysml::package(name = "Apollo1113Context")]
#[sysml::import("Apollo1113Types::*")]
#[sysml::import("Apollo1113Subsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level Apollo 11 and Apollo 13 system: Saturn V stack, command and service module and
    /// Lunar Module.
    /// Provenance: Saturn V › Specifications; Apollo command and service module › Development history › Specifications; Apollo Lunar Module › Specifications
    #[sysml::part]
    #[sysml::connect(
        tbd = "CSM sits on top of the Saturn V; the adapter protocol is not given in the source",
        name = "saturnVToCsm",
        from = saturn_v.csm_mount,
        to = csm.stack_attach
    )]
    #[sysml::connect(
        tbd = "docking interface between command module and Lunar Module; protocol not given in the source",
        name = "csmDockingToLm",
        from = csm.docking,
        to = lm.docking
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct Apollo1113System {
        #[sysml::part]
        pub saturn_v: SaturnVLaunchVehicle,
        #[sysml::part]
        pub csm: CommandServiceModule,
        #[sysml::part]
        pub lm: LunarModule,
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
        assert!(sysml.contains("package Apollo1113Context"));

        let audit = audit_model_with_stdlib("apollo_11_13", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "apollo_11_13 audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("apollo_11_13", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }
}
