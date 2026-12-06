//! `ApiApollo` system model: Apollo 11 and Apollo 13 shared hardware
//! (Saturn V, Command/Service Module, Lunar Module, Apollo Guidance Computer).
//!
//! Layered structure:
//! 1. `ApiApolloTypes`        - payload items, ports, interfaces.
//! 2. `ApiApolloRequirements` - requirements with document provenance.
//! 3. `ApiApolloSubsystems`   - reusable part definitions (the "boxes").
//! 4. `ApiApolloContext`      - ONE top-level context part composing the vehicles.
//!
//! Unit conversions: source values in lbf, lb, ft and ft/s are converted to SI
//! (1 lbf = 4.4482216 N, 1 lb = 0.45359237 kg, 1 ft = 0.3048 m, 1 ft/s = 0.3048 m/s).
//! Original source values are noted in each `///` doc comment.

use sysml_dsl::prelude::*;

/// Layer 1 (`ApiApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "ApiApolloTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Abstract parent for all Apollo interfaces.
    #[sysml::interface(abstract)]
    pub struct ApolloChannel {}

    /// Electrical power carried from the fuel cells to vehicle loads.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ElectricalPowerSignal {
        #[sysml::attr(default = 0.0, unit = "W")]
        pub power: Quantity<f64>,
    }

    /// Thrust command issued by a guidance computer to a propulsion engine.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct ThrustCommandSignal {
        #[sysml::attr(default = 0.0, unit = "N")]
        pub thrust_command: Quantity<f64>,
    }

    /// Propellant mass flow delivered to an engine.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PropellantFlowSignal {
        #[sysml::attr(default = 0.0, unit = "kg/s")]
        pub flow: Quantity<f64>,
    }

    /// Electrical power output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: ElectricalPowerSignal,
    }

    /// Thrust command output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandPort {
        #[sysml::out_item]
        pub command: ThrustCommandSignal,
    }

    /// Propellant flow output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PropellantPort {
        #[sysml::out_item]
        pub flow: PropellantFlowSignal,
    }

    /// Electrical power interface.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// Thrust command interface (guidance computer to engine).
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct CommandLink {
        #[sysml::end]
        pub source: CommandPort,
        #[sysml::end]
        pub sink: Conjugated<CommandPort>,
    }

    /// Propellant feed interface (tanks to engine).
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct PropellantLink {
        #[sysml::end]
        pub source: PropellantPort,
        #[sysml::end]
        pub sink: Conjugated<PropellantPort>,
    }
}

/// Layer 2 (`ApiApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "ApiApolloRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Descent stage shall deliver the vehicle to an elliptical descent orbit with a pericynthion
    /// of 50000 ft (15240 m) as designed. Source gives this as the design value; it is used here
    /// as the upper bound for the pericynthion.
    #[sysml::requirement(id = "AP-REQ-LM-001")]
    #[sysml::rationale("Source: Descent propulsion system › Requirements")]
    #[sysml::require_constraint(measured_pericynthion <= max_pericynthion)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentOrbitRequirement {
        /// LIMIT: 50000 ft converted to metres (source: Descent propulsion system › Requirements).
        #[sysml::attr(default = 15240.0, unit = "m")]
        pub max_pericynthion: Quantity<f64>,
        /// EVIDENCE: no default; a test / verification case supplies it.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_pericynthion: Quantity<f64>,
    }

    /// Guidance computer shall keep the landing mission going despite program-alarm overloads
    /// (the 1201 / 1202 alarms on Apollo 11 did not abort the landing). Source gives no numeric
    /// alarm limit, so the limit is TBD.
    #[sysml::requirement(id = "AP-REQ-AGC-001")]
    #[sysml::rationale("Source: Apollo Guidance Computer › Design › Software")]
    #[sysml::require_constraint(measured_program_alarm_count <= max_program_alarm_count)]
    #[derive(Debug, Clone, Copy)]
    pub struct ProgramAlarmRequirement {
        /// LIMIT: not stated in the source document.
        #[sysml::attr(
            dimensionless,
            tbd_value = "program-alarm count limit not stated in source; copy it from the source document"
        )]
        pub max_program_alarm_count: f64,
        /// EVIDENCE: no default; a test / verification case supplies it.
        #[sysml::attr(dimensionless, evidence)]
        pub measured_program_alarm_count: f64,
    }
}

/// Layer 3 (`ApiApolloSubsystems`): reusable hardware blueprints (`part def`).
#[sysml::package(name = "ApiApolloSubsystems")]
#[sysml::import("ApiApolloTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Abstract Saturn V stage blueprint: common parent of the S-IC, S-II and S-IVB stages.
    /// Provenance: Saturn V › Specifications.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct LaunchStage {}

    /// Abstract rocket propulsion unit blueprint: common parent of the SPS, DPS and APS engines.
    /// Provenance: Apollo command and service module › Development history › Specifications;
    /// Apollo Lunar Module › Specifications.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct PropulsionUnit {}

    /// Rocketdyne F-1 booster engine (Saturn V S-IC, five per stage).
    /// Provenance: Rocketdyne F-1 › Design (1,500,000 lbf per engine converted to N).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct F1Engine {
        /// Sea-level thrust per engine: 1,500,000 lbf = 6672332 N.
        #[sysml::attr(default = 6672332.0, unit = "N")]
        pub sea_level_thrust: Quantity<f64>,
    }

    /// Rocketdyne J-2 upper-stage engine (Saturn V S-II and S-IVB).
    /// Provenance: Saturn V › Specifications › S-II second stage; Saturn V › Mission profile › S-IVB sequence.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct J2Engine {
        #[sysml::attr(
            unit = "N",
            tbd_value = "per-engine J-2 vacuum thrust not stated in the verified sources (stage totals only)"
        )]
        pub vacuum_thrust: Quantity<f64>,
    }

    /// Saturn V first stage (S-IC), five F-1 engines.
    /// Provenance: Saturn V › Specifications › S-IC first stage (converted from lbf / lb to SI).
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Burn time of approximately 150 s.
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(default = 5.0, dimensionless)]
        pub engine_count: f64,
        /// 7,500,000 lbf sea-level thrust = 33361662 N.
        #[sysml::attr(default = 33361662.0, unit = "N")]
        pub sea_level_thrust: Quantity<f64>,
        /// Fully fueled mass 4,881,000 lb = 2213985 kg.
        #[sysml::attr(default = 2213985.0, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
        /// Dry mass about 303,000 lb = 137439 kg.
        #[sysml::attr(default = 137439.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::part]
        pub engine: F1Engine,
    }

    /// Saturn V second stage (S-II), five J-2 engines.
    /// Provenance: Saturn V › Specifications › S-II second stage (converted from lbf / lb to SI).
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIIStage {
        /// Burn time 395 s.
        #[sysml::attr(default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(default = 5.0, dimensionless)]
        pub engine_count: f64,
        /// 1,000,000 lbf vacuum thrust = 4448222 N.
        #[sysml::attr(default = 4448222.0, unit = "N")]
        pub vacuum_thrust: Quantity<f64>,
        /// Fully fueled mass 1,037,000 lb = 470375 kg.
        #[sysml::attr(default = 470375.0, unit = "kg")]
        pub fueled_mass: Quantity<f64>,
        /// Dry mass about 95,000 lb = 43091 kg.
        #[sysml::attr(default = 43091.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::part]
        pub engine: J2Engine,
    }

    /// Saturn V third stage (S-IVB), one J-2 engine, restarted for trans-lunar injection.
    /// Provenance: Saturn V › Mission profile › S-IVB sequence.
    #[sysml::part]
    #[sysml::specializes(LaunchStage)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIVBStage {
        /// First burn of about 2.5 min until cutoff = 150 s.
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        #[sysml::attr(default = 1.0, dimensionless)]
        pub engine_count: f64,
        #[sysml::part]
        pub engine: J2Engine,
    }

    /// Saturn V instrument unit (hosts the Launch Vehicle Digital Computer).
    /// Provenance: Apollo Guidance Computer › Operation (LVDC on the Saturn V instrument unit).
    #[sysml::part]
    #[sysml::tbd(
        reason = "instrument unit attributes not captured from verified sources; only the LVDC is noted",
        resolve_by = "preliminary"
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {}

    /// Saturn V launch vehicle: three stages plus the instrument unit.
    /// Provenance: Saturn V › Specifications (363 ft = 110.6 m tall, LEO payload about 140000 kg,
    /// about 43500 kg to the Moon).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SaturnVLaunchVehicle {
        /// Height 363 ft = 110.6 m.
        #[sysml::attr(default = 110.6, unit = "m")]
        pub height: Quantity<f64>,
        /// Low Earth orbit payload capacity about 140000 kg.
        #[sysml::attr(default = 140000.0, unit = "kg")]
        pub leo_payload_mass: Quantity<f64>,
        /// Payload sent toward the Moon about 43500 kg.
        #[sysml::attr(default = 43500.0, unit = "kg")]
        pub lunar_payload_mass: Quantity<f64>,
        #[sysml::part]
        pub sic: SIcStage,
        #[sysml::part]
        pub sii: SIIStage,
        #[sysml::part]
        pub sivb: SIVBStage,
        #[sysml::part]
        pub iu: InstrumentUnit,
    }

    /// Apollo Guidance Computer (one in the CM, one in the LM).
    /// Provenance: Apollo Guidance Computer › Design › Logic hardware; Apollo Guidance Computer › Operation.
    #[sysml::part]
    #[sysml::satisfy(req = ProgramAlarmRequirement, id = "AP-REQ-AGC-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Block II integrated circuit count, about 2800 (Block I used 4100).
        #[sysml::attr(default = 2800.0, dimensionless)]
        pub ic_count: f64,
        /// 16-bit word length (15 data bits plus one parity bit).
        #[sysml::attr(default = 16.0, dimensionless)]
        pub word_bit_count: f64,
    }

    /// Command Module guidance section (hosts the CM AGC).
    /// Provenance: Apollo Guidance Computer › Operation (AGC in the command module).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }

    /// Service Propulsion System (SPS) engine.
    /// Provenance: Apollo command and service module › Development history › Specifications
    /// (lbf and lb converted to SI).
    #[sysml::part]
    #[sysml::specializes(PropulsionUnit)]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionSystem {
        /// SPS engine thrust 20500 lbf = 91189 N.
        #[sysml::attr(default = 91189.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// SPS specific impulse 314 s.
        #[sysml::attr(default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// SPS engine propellants 40590 lb = 18411 kg.
        #[sysml::attr(default = 18411.0, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// Service Module electrical power system: fuel cells that combine hydrogen and oxygen.
    /// Provenance: Apollo command and service module › Development history › Electrical power system;
    /// Specifications (three 1.4 kW 30 V DC fuel cells).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ElectricalPowerSystem {
        /// Fuel cell count: three.
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: f64,
        /// Rated power per fuel cell: 1.4 kW.
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub rated_power_per_cell: Quantity<f64>,
        /// DC bus voltage: 30 V.
        #[sysml::attr(default = 30.0, unit = "V")]
        pub bus_voltage: Quantity<f64>,
        /// Electrical power output to vehicle loads.
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Service Module reactant tanks (cryogenic hydrogen and oxygen feeding the fuel cells).
    /// Configuration for Apollo 11 and Apollo 13: two oxygen tanks. A third oxygen tank was added
    /// after Apollo 13.
    /// Provenance: Apollo command and service module › Development history › Electrical power system.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactantTankSet {
        #[sysml::attr(default = 2.0, dimensionless)]
        pub oxygen_tank_count: f64,
        /// Each spherical LOX tank holds 326 lb = 147.9 kg.
        #[sysml::attr(default = 147.9, unit = "kg")]
        pub oxygen_mass_per_tank: Quantity<f64>,
        #[sysml::attr(default = 2.0, dimensionless)]
        pub hydrogen_tank_count: f64,
        /// Each hydrogen tank holds 29 lb = 13.2 kg.
        #[sysml::attr(default = 13.2, unit = "kg")]
        pub hydrogen_mass_per_tank: Quantity<f64>,
    }

    /// Service Module: service propulsion, electrical power and reactant tanks.
    /// Provenance: Apollo command and service module › Development history.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        #[sysml::part]
        pub sps: ServicePropulsionSystem,
        #[sysml::part]
        pub eps: ElectricalPowerSystem,
        #[sysml::part]
        pub tanks: ReactantTankSet,
    }

    /// Command and Service Module (CSM) composite.
    /// Provenance: Apollo command and service module › Development history › Specifications
    /// (mass 54060 lb = 24521 kg; spacecraft delta-v 9200 ft/s = 2804 m/s).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandServiceModule {
        #[sysml::attr(default = 24521.0, unit = "kg")]
        pub mass: Quantity<f64>,
        #[sysml::attr(default = 2804.0, unit = "m/s")]
        pub spacecraft_delta_v: Quantity<f64>,
        #[sysml::part]
        pub cm: CommandModule,
        #[sysml::part]
        pub sm: ServiceModule,
    }

    /// LM descent engine (DPS, TRW LMDE, VTR-10). Throttleable hypergolic engine.
    /// Provenance: Descent propulsion system (thrust 10125 lbf = 45038 N; Isp 311 s;
    /// 18000 lb propellant = 8165 kg; engine 394 lb = 179 kg).
    #[sysml::part]
    #[sysml::specializes(PropulsionUnit)]
    #[sysml::satisfy(req = DescentOrbitRequirement, id = "AP-REQ-LM-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentPropulsionSystem {
        /// Maximum thrust 10125 lbf = 45038 N.
        #[sysml::attr(default = 45038.0, unit = "N")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        #[sysml::attr(default = 8165.0, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        #[sysml::attr(default = 179.0, unit = "kg")]
        pub engine_mass: Quantity<f64>,
        /// Thrust command input from the LM guidance computer.
        #[sysml::port]
        pub command_in: Conjugated<CommandPort>,
    }

    /// LM descent stage: octagonal, four landing legs, DPS engine and tanks.
    /// Provenance: Apollo Lunar Module › Specifications › Descent stage (mass 22783 lb = 10334 kg).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModuleDescentStage {
        #[sysml::attr(default = 10334.0, unit = "kg")]
        pub mass_with_propellant: Quantity<f64>,
        #[sysml::attr(default = 4.0, dimensionless)]
        pub landing_leg_count: f64,
        #[sysml::part]
        pub dps: DescentPropulsionSystem,
    }

    /// LM ascent engine (APS, Bell LMAE). Thrust 3500 lbf = 15569 N.
    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage.
    #[sysml::part]
    #[sysml::specializes(PropulsionUnit)]
    #[derive(Debug, Clone, Copy)]
    pub struct AscentPropulsionSystem {
        #[sysml::attr(default = 15569.0, unit = "N")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(default = 311.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        /// APS propellant 5187 lb = 2353 kg.
        #[sysml::attr(default = 2353.0, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
    }

    /// LM ascent stage: crew cabin, APS, RCS and rendezvous equipment.
    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    /// (dry mass 4740 lb = 2150 kg; gross 10300 lb = 4672 kg).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModuleAscentStage {
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
        #[sysml::attr(default = 2150.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(default = 4672.0, unit = "kg")]
        pub gross_mass: Quantity<f64>,
        #[sysml::attr(default = 16.0, dimensionless)]
        pub rcs_thruster_count: f64,
        #[sysml::part]
        pub aps: AscentPropulsionSystem,
    }

    /// Lunar Module composite: descent stage, ascent stage and the LM AGC.
    /// Provenance: Apollo Lunar Module › Specifications; Apollo Guidance Computer › Operation.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LunarModule {
        #[sysml::part]
        pub descent: LunarModuleDescentStage,
        #[sysml::part]
        pub ascent: LunarModuleAscentStage,
        #[sysml::part]
        pub agc: ApolloGuidanceComputer,
    }
}

/// Layer 4 (`ApiApolloContext`): the single top-level context composing the vehicles.
#[sysml::package(name = "ApiApolloContext")]
#[sysml::import("ApiApolloTypes::*")]
#[sysml::import("ApiApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::*;

    /// Top-level Apollo 11 / Apollo 13 hardware context: Saturn V, CSM and LM.
    /// Provenance: Saturn V › Specifications; Apollo command and service module; Apollo Lunar Module.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApiApolloSystem {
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
        assert!(sysml.contains("package ApiApolloContext"));

        let audit = audit_model_with_stdlib("api_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "api_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("api_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn requirements_are_emitted_and_satisfied() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'AP-REQ-LM-001'> DescentOrbitRequirement"));
        assert!(sysml.contains("requirement def <'AP-REQ-AGC-001'> ProgramAlarmRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn open_gaps_are_tbds_not_numbers() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert!(!tbds.is_empty(), "expected TBD entries for open source gaps");
    }
}
