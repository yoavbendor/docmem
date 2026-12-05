//! `H55aApollo` system model: Apollo 11 and Apollo 13 shared hardware (Saturn V stages,
//! CSM, Lunar Module, Apollo Guidance Computer). Layers:
//! 1. `H55aApolloTypes`        - items, ports, interfaces.
//! 2. `H55aApolloRequirements` - requirements with document provenance.
//! 3. `H55aApolloSubsystems`   - reusable part definitions.
//! 4. `H55aApolloContext`      - single top-level context composing subsystems.
//!
//! Units: SI on `Quantity<f64>`; imperial source values converted (lbf x 4.4482216 = N,
//! lb x 0.45359237 = kg, ft/s x 0.3048 = m/s, ft x 0.3048 = m, nmi/ft conversions as noted).

use sysml_dsl::prelude::*;

/// Layer 1 (`H55aApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "H55aApolloTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Abstract parent for the three Apollo mission interfaces.
    #[sysml::interface(abstract)]
    pub struct ApolloChannel {}

    /// Electrical power carried over the service-module-to-command-module umbilical.
    /// Voltage: 30 V DC fuel-cell output (source: CSM Development history › Specifications).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerFeed {
        #[sysml::attr(default = 30.0, unit = "V")]
        pub voltage: Quantity<f64>,
    }

    /// Guidance command from the Apollo Guidance Computer to the descent engine throttle.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct GuidanceCommand {
        #[sysml::attr(default = 0.0, unit = "N")]
        pub thrust_command: Quantity<f64>,
    }

    /// Docking latch load between the command module and the LM ascent stage.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DockingLoad {
        #[sysml::attr(unit = "N", tbd_value = "docking latch load not stated in the source documents")]
        pub latch_force: Quantity<f64>,
    }

    /// Electrical power output/input port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: PowerFeed,
    }

    /// Guidance command output port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct GuidancePort {
        #[sysml::out_item]
        pub command: GuidanceCommand,
    }

    /// Docking port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DockingPort {
        #[sysml::out_item]
        pub load: DockingLoad,
    }

    /// Electrical power interface (umbilical).
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// Guidance command interface (AGC to descent engine throttle).
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct GuidanceLink {
        #[sysml::end]
        pub source: GuidancePort,
        #[sysml::end]
        pub sink: Conjugated<GuidancePort>,
    }

    /// Docking interface between command module and LM ascent stage.
    #[sysml::interface]
    #[sysml::specializes(ApolloChannel)]
    pub struct DockingLink {
        #[sysml::end]
        pub source: DockingPort,
        #[sysml::end]
        pub sink: Conjugated<DockingPort>,
    }
}

/// Layer 2 (`H55aApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "H55aApolloRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// The descent propulsion system transfers the LM from a 60 nmi circular lunar parking orbit
    /// to an elliptical descent orbit with pericynthion of 50000 ft (15240 m); the LM perilune is
    /// dropped to within about 50000 ft of the surface before powered descent.
    #[sysml::requirement(id = "SYS-REQ-001")]
    #[sysml::rationale("Source: Descent propulsion system › Requirements; Apollo Lunar Module › Operational profile")]
    #[sysml::require_constraint(measured_pericynthion <= max_pericynthion)]
    #[derive(Debug, Clone, Copy)]
    pub struct DescentOrbitPericynthionRequirement {
        /// LIMIT: 50000 ft converted to metres (50000 x 0.3048).
        #[sysml::attr(unit = "m", default = 15240.0)]
        pub max_pericynthion: Quantity<f64>,
        /// EVIDENCE: supplied by a test or flight measurement.
        #[sysml::attr(unit = "m", evidence)]
        pub measured_pericynthion: Quantity<f64>,
    }
}

/// Layer 3 (`H55aApolloSubsystems`): reusable hardware blueprints.
#[sysml::package(name = "H55aApolloSubsystems")]
#[sysml::import("H55aApolloTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Provenance: Saturn V › Specifications › S-IC first stage
    /// Sea-level thrust 7,500,000 lbf converted to N; dry mass 303,000 lb converted to kg.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SicFirstStage {
        #[sysml::attr(default = 33361662.0, unit = "N")]
        pub sea_level_thrust: Quantity<f64>,
        #[sysml::attr(default = 137438.8, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(default = 150.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Five Rocketdyne F-1 engines (quincunx arrangement).
        #[sysml::attr(default = 5.0, dimensionless)]
        pub f1_engine_count: f64,
    }

    /// Provenance: Saturn V › Specifications › S-II second stage
    /// Vacuum thrust 1,000,000 lbf converted to N; dry mass 95,000 lb converted to kg.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SiiSecondStage {
        #[sysml::attr(default = 4448221.6, unit = "N")]
        pub vacuum_thrust: Quantity<f64>,
        #[sysml::attr(default = 43091.3, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(default = 395.0, unit = "s")]
        pub burn_time: Quantity<f64>,
        /// Five Rocketdyne J-2 engines.
        #[sysml::attr(default = 5.0, dimensionless)]
        pub j2_engine_count: f64,
    }

    /// Provenance: Saturn V › Specifications › S-IVB third stage
    /// Thrust 225,000 lbf converted to N; dry mass 33,600 lb converted to kg; first burn 165 s.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SivbThirdStage {
        #[sysml::attr(default = 1000849.9, unit = "N")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(default = 15240.7, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(default = 165.0, unit = "s")]
        pub first_burn_time: Quantity<f64>,
        /// One Rocketdyne J-2 engine, restarted for trans-lunar injection.
        #[sysml::attr(default = 1.0, dimensionless)]
        pub j2_engine_count: f64,
    }

    /// Provenance: Apollo command and service module (overview)
    /// Conical crew cabin carrying three astronauts; docking hatch to the LM.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        #[sysml::attr(default = 3.0, dimensionless)]
        pub crew_count: f64,
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::port]
        pub dock_port: DockingPort,
    }

    /// Provenance: Apollo command and service module › Development history › Specifications
    /// SPS thrust 20,500 lbf converted to N; propellant 40,590 lb converted to kg;
    /// spacecraft delta-v 9,200 ft/s converted to m/s.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServicePropulsionSystem {
        #[sysml::attr(default = 91188.5, unit = "N")]
        pub thrust: Quantity<f64>,
        #[sysml::attr(default = 314.0, unit = "s")]
        pub specific_impulse: Quantity<f64>,
        #[sysml::attr(default = 18411.3, unit = "kg")]
        pub propellant_mass: Quantity<f64>,
        #[sysml::attr(default = 2804.2, unit = "m/s")]
        pub spacecraft_delta_v: Quantity<f64>,
    }

    /// Provenance: Apollo command and service module › Development history › Electrical power system
    /// Three 1.4 kW 30 V DC fuel cells; two LH2 tanks (29 lb each) and two LOX tanks (326 lb each)
    /// as flown on Apollo 11 and 13. Masses converted from lb to kg.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct FuelCellPowerSystem {
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: f64,
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub fuel_cell_rating: Quantity<f64>,
        #[sysml::attr(default = 2.0, dimensionless)]
        pub hydrogen_tank_count: f64,
        #[sysml::attr(default = 13.2, unit = "kg")]
        pub hydrogen_mass_per_tank: Quantity<f64>,
        #[sysml::attr(default = 2.0, dimensionless)]
        pub oxygen_tank_count: f64,
        #[sysml::attr(default = 147.9, unit = "kg")]
        pub oxygen_mass_per_tank: Quantity<f64>,
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Descent stage
    /// Descent propulsion system (DPS, TRW LMDE): 10,125 lbf max thrust, 311 s Isp,
    /// 18,000 lb propellant in four tanks, 8,100 ft/s delta-v, 22,783 lb mass incl. propellant.
    /// Throttleable 10%–60% of full thrust. Converted from imperial units.
    #[sysml::part]
    #[sysml::satisfy(req = DescentOrbitPericynthionRequirement, id = "SYS-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct LmDescentStage {
        #[sysml::attr(default = 45038.0, unit = "N")]
        pub dps_max_thrust: Quantity<f64>,
        #[sysml::attr(default = 311.0, unit = "s")]
        pub dps_specific_impulse: Quantity<f64>,
        #[sysml::attr(default = 8164.7, unit = "kg")]
        pub dps_propellant_mass: Quantity<f64>,
        #[sysml::attr(default = 2468.9, unit = "m/s")]
        pub dps_delta_v: Quantity<f64>,
        #[sysml::attr(default = 10334.2, unit = "kg")]
        pub mass_with_propellant: Quantity<f64>,
        #[sysml::attr(default = 4.0, dimensionless)]
        pub dps_propellant_tank_count: f64,
        #[sysml::port]
        pub throttle_in: Conjugated<GuidancePort>,
    }

    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    /// APS 3,500 lbf and 311 s Isp; 5,187 lb APS propellant; sixteen 100 lbf RCS thrusters;
    /// crew of 2; dry 4,740 lb and gross 10,300 lb mass. Converted from imperial units.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LmAscentStage {
        #[sysml::attr(default = 15568.8, unit = "N")]
        pub aps_thrust: Quantity<f64>,
        #[sysml::attr(default = 311.0, unit = "s")]
        pub aps_specific_impulse: Quantity<f64>,
        #[sysml::attr(default = 2352.8, unit = "kg")]
        pub aps_propellant_mass: Quantity<f64>,
        #[sysml::attr(default = 16.0, dimensionless)]
        pub rcs_thruster_count: f64,
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
        #[sysml::attr(default = 2150.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        #[sysml::attr(default = 4672.0, unit = "kg")]
        pub gross_mass: Quantity<f64>,
        #[sysml::port]
        pub dock_port: Conjugated<DockingPort>,
    }

    /// Provenance: Apollo Guidance Computer (overview) and › Design › Software
    /// Block II AGC: 2,048 words erasable core, 36,864 words core rope, 2.048 MHz crystal clock,
    /// 11.72 µs memory cycle time.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        #[sysml::attr(default = 2048.0, dimensionless)]
        pub erasable_word_count: f64,
        #[sysml::attr(default = 36864.0, dimensionless)]
        pub rope_word_count: f64,
        #[sysml::attr(default = 2048000.0, unit = "Hz")]
        pub clock_frequency: Quantity<f64>,
        #[sysml::attr(default = 0.00001172, unit = "s")]
        pub cycle_time: Quantity<f64>,
        #[sysml::port]
        pub cmd_out: GuidancePort,
    }
}

/// Layer 4 (`H55aApolloContext`): the single top-level context composing and wiring the hardware.
#[sysml::package(name = "H55aApolloContext")]
#[sysml::import("H55aApolloTypes::*")]
#[sysml::import("H55aApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Apollo 11 / Apollo 13 hardware context.
    #[sysml::part]
    #[sysml::connect(
        interface = PowerLink,
        name = "smFuelCellToCmPower",
        from = fuel_cell_power.power_out,
        to = command_module.power_in
    )]
    #[sysml::connect(
        interface = GuidanceLink,
        name = "lmAgcToDescentThrottle",
        from = lm_agc.cmd_out,
        to = lm_descent_stage.throttle_in
    )]
    #[sysml::connect(
        interface = DockingLink,
        name = "cmToLmDocking",
        from = command_module.dock_port,
        to = lm_ascent_stage.dock_port
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct H55aApolloSystem {
        #[sysml::part]
        pub sic_stage: SicFirstStage,
        #[sysml::part]
        pub sii_stage: SiiSecondStage,
        #[sysml::part]
        pub sivb_stage: SivbThirdStage,
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_propulsion: ServicePropulsionSystem,
        #[sysml::part]
        pub fuel_cell_power: FuelCellPowerSystem,
        #[sysml::part]
        pub lm_descent_stage: LmDescentStage,
        #[sysml::part]
        pub lm_ascent_stage: LmAscentStage,
        #[sysml::part]
        pub cm_agc: ApolloGuidanceComputer,
        #[sysml::part]
        pub lm_agc: ApolloGuidanceComputer,
    }
}

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules into one model.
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
        assert!(sysml.contains("package H55aApolloContext"));

        let audit = audit_model_with_stdlib("h55a_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "h55a_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("h55a_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn descent_pericynthion_requirement_is_satisfied_by_descent_stage() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'SYS-REQ-001'> DescentOrbitPericynthionRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn docking_latch_load_is_a_tbd_not_a_number() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert_eq!(tbds.len(), 1, "{tbds:#?}");
    }
}
