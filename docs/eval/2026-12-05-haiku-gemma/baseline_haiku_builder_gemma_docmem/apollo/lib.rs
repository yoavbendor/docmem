//! `GemmaApollo` system model: Apollo 11 and Apollo 13 missions and shared hardware.
//!
//! Layered structure:
//! 1. `GemmaApolloTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `GemmaApolloRequirements` - requirements with document provenance.
//! 3. `GemmaApolloSubsystems`   - reusable part definitions (the "boxes").
//! 4. `GemmaApolloContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! Sources: Saturn V, Apollo command and service module, Apollo Lunar Module (KB subset).
//! Non-SI source values are converted to SI; originals are noted in `///` comments.

use sysml_dsl::prelude::*;

/// Layer 1 (`GemmaApolloTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "GemmaApolloTypes")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Command payload carried from the Instrument Unit guidance to a stage.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandSignal {
        #[sysml::attr(default = 0.0, unit = "W")]
        pub setpoint: Quantity<f64>,
    }

    /// Status payload fed back from a stage.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StatusSignal {
        #[sysml::attr(default = 0.0, unit = "W")]
        pub measured: Quantity<f64>,
    }

    /// Directed command output port (connect to `Conjugated<CommandPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CommandPort {
        #[sysml::out_item]
        pub command: CommandSignal,
    }

    /// Directed status output port (connect to `Conjugated<StatusPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct StatusPort {
        #[sysml::out_item]
        pub status: StatusSignal,
    }

    /// Typed interface carrying guidance commands (Instrument Unit to stage).
    #[sysml::interface]
    pub struct CommandLink {
        #[sysml::end]
        pub source: CommandPort,
        #[sysml::end]
        pub sink: Conjugated<CommandPort>,
    }

    /// Typed interface carrying status feedback (stage to Instrument Unit).
    #[sysml::interface]
    pub struct StatusLink {
        #[sysml::end]
        pub source: StatusPort,
        #[sysml::end]
        pub sink: Conjugated<StatusPort>,
    }
}

/// Layer 2 (`GemmaApolloRequirements`): requirements with explicit document provenance.
#[sysml::package(name = "GemmaApolloRequirements")]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Saturn V S-IVB: the single J-2 engine thrust is stated as 225,000 lbf (1,000,850 N).
    #[sysml::requirement(id = "APOLLO-REQ-001")]
    #[sysml::rationale("Source: Saturn V › Specifications › S-IVB third stage (single J-2 engine, 225000 lbf)")]
    #[sysml::require_constraint(measured_thrust <= max_thrust)]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbThrustRequirement {
        /// LIMIT: 225,000 lbf = 1,000,850 N (source value used as the design limit).
        #[sysml::attr(default = 1000850.0, unit = "N")]
        pub max_thrust: Quantity<f64>,
        /// EVIDENCE: no default; a test or verification case supplies it.
        #[sysml::attr(unit = "N", evidence)]
        pub measured_thrust: Quantity<f64>,
    }

    /// Apollo Lunar Module descent stage: DPS full thrust is stated as 10,125 lbf (45,038 N),
    /// throttleable between 10% and 60% of full thrust.
    #[sysml::requirement(id = "APOLLO-REQ-002")]
    #[sysml::rationale("Source: Apollo Lunar Module › Specifications › Descent stage (DPS 10125 lbf, throttle 10%-60%)")]
    #[sysml::require_constraint(measured_dps_thrust <= max_dps_thrust)]
    #[derive(Debug, Clone, Copy)]
    pub struct LmDescentThrustRequirement {
        /// LIMIT: 10,125 lbf = 45,038 N (source value used as the design limit).
        #[sysml::attr(default = 45038.0, unit = "N")]
        pub max_dps_thrust: Quantity<f64>,
        /// EVIDENCE: no default; a test or verification case supplies it.
        #[sysml::attr(unit = "N", evidence)]
        pub measured_dps_thrust: Quantity<f64>,
    }

    /// Apollo Guidance Computer: the source names the manufacturer but gives no cycle-time limit.
    #[sysml::requirement(id = "APOLLO-REQ-003")]
    #[sysml::rationale("Source: Apollo Lunar Module › History › Contract letting and construction location (AGC by Raytheon; no performance limit stated)")]
    #[sysml::require_constraint(measured_cycle_time <= max_cycle_time)]
    #[derive(Debug, Clone, Copy)]
    pub struct AgcCycleTimeRequirement {
        /// LIMIT: not stated in any source passage read so far.
        #[sysml::attr(unit = "s", tbd_value = "AGC cycle-time limit not stated in the KB: copy it from the source document")]
        pub max_cycle_time: Quantity<f64>,
        /// EVIDENCE: no default; a test or verification case supplies it.
        #[sysml::attr(unit = "s", evidence)]
        pub measured_cycle_time: Quantity<f64>,
    }
}

/// Layer 3 (`GemmaApolloSubsystems`): reusable subsystem blueprints (`part def`).
#[sysml::package(name = "GemmaApolloSubsystems")]
#[sysml::import("GemmaApolloTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Saturn V S-IC first stage (Boeing; five F-1 engines; RP-1 / LOX).
    /// Provenance: Saturn V › Specifications › S-IC first stage › Structure
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIcStage {
        /// Five F-1 engines on the S-IC.
        #[sysml::attr(default = 5.0, dimensionless)]
        pub engine_count: f64,
        /// Lower thrust ring holddown points.
        #[sysml::attr(default = 4.0, dimensionless)]
        pub holddown_point_count: f64,
    }

    /// Saturn V S-II second stage (five J-2 engines; LH2 / LOX).
    /// Provenance: Saturn V › Mission profile › S-II sequence
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SIiStage {
        /// Five J-2 engines on the S-II.
        #[sysml::attr(default = 5.0, dimensionless)]
        pub engine_count: f64,
    }

    /// Saturn V S-IVB third stage (one J-2 engine; LH2 / LOX; IU attach point on the forward skirt).
    /// Provenance: Saturn V › Specifications › S-IVB third stage
    #[sysml::part]
    #[sysml::satisfy(req = SIvbThrustRequirement, id = "APOLLO-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct SIvbStage {
        #[sysml::port]
        pub cmd_in: Conjugated<CommandPort>,
        #[sysml::port]
        pub status_out: StatusPort,
        /// One J-2 engine.
        #[sysml::attr(default = 1.0, dimensionless)]
        pub engine_count: f64,
        /// Single J-2 engine thrust: 225,000 lbf = 1,000,850 N.
        #[sysml::attr(default = 1000850.0, unit = "N")]
        pub thrust: Quantity<f64>,
        /// Dry mass: about 33,600 lb = 15,241 kg.
        #[sysml::attr(default = 15241.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Fully fueled mass: about 265,600 lb = 120,474 kg.
        #[sysml::attr(default = 120474.0, unit = "kg")]
        pub gross_mass: Quantity<f64>,
    }

    /// Saturn V Instrument Unit: computes the closed-loop guidance and commands the S-IVB.
    /// Provenance: Saturn V › Mission profile › S-II sequence
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct InstrumentUnit {
        #[sysml::port]
        pub cmd_out: CommandPort,
        #[sysml::port]
        pub status_in: Conjugated<StatusPort>,
    }

    /// Apollo command module: pressurized crew capsule with ablative heat shield.
    /// Provenance: Apollo command and service module › Development history › Construction
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CommandModule {
        /// Ablative heat shield, about 3,000 lb = 1,361 kg.
        #[sysml::attr(default = 1361.0, unit = "kg")]
        pub heat_shield_mass: Quantity<f64>,
    }

    /// Apollo service module: unpressurized cylinder with SPS, fuel cells and cryogenic tanks.
    /// Provenance: Apollo command and service module › Development history › Construction and Specifications
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ServiceModule {
        /// Diameter 12 ft 10 in = 3.912 m.
        #[sysml::attr(default = 3.912, unit = "m")]
        pub diameter: Quantity<f64>,
        /// Length 14 ft 10 in = 4.521 m.
        #[sysml::attr(default = 4.521, unit = "m")]
        pub length: Quantity<f64>,
        /// SPS engine thrust 20,500 lbf = 91,189 N.
        #[sysml::attr(default = 91189.0, unit = "N")]
        pub sps_thrust: Quantity<f64>,
        /// SPS specific impulse 314 s.
        #[sysml::attr(default = 314.0, unit = "s")]
        pub sps_isp: Quantity<f64>,
        /// Spacecraft delta-v 9,200 ft/s = 2,804 m/s.
        #[sysml::attr(default = 2804.0, unit = "m/s")]
        pub spacecraft_delta_v: Quantity<f64>,
        /// Three electrical power fuel cells.
        #[sysml::attr(default = 3.0, dimensionless)]
        pub fuel_cell_count: f64,
        /// Rated power per fuel cell: 1.4 kW = 1,400 W.
        #[sysml::attr(default = 1400.0, unit = "W")]
        pub fuel_cell_rated_power: Quantity<f64>,
        /// Liquid oxygen tanks (spherical, 26 in diameter); a third tank was added after the Apollo 13 accident.
        #[sysml::attr(default = 2.0, dimensionless)]
        pub oxygen_tank_count: f64,
        /// Liquid hydrogen tanks (hemispherical-cylindrical, 31.75 in diameter).
        #[sysml::attr(default = 2.0, dimensionless)]
        pub hydrogen_tank_count: f64,
    }

    /// Apollo Lunar Module descent stage: DPS engine, four propellant tanks, landing gear.
    /// Provenance: Apollo Lunar Module › Specifications › Descent stage
    #[sysml::part]
    #[sysml::satisfy(req = LmDescentThrustRequirement, id = "APOLLO-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct LmDescentStage {
        /// Height 10 ft 7.2 in = 3.231 m (excluding landing probes).
        #[sysml::attr(default = 3.231, unit = "m")]
        pub height: Quantity<f64>,
        /// Width/depth with landing gear extended: 31.0 ft = 9.449 m.
        #[sysml::attr(default = 9.449, unit = "m")]
        pub width_gear_extended: Quantity<f64>,
        /// Mass including propellant: 22,783 lb = 10,334 kg.
        #[sysml::attr(default = 10334.0, unit = "kg")]
        pub mass: Quantity<f64>,
        /// DPS full thrust 10,125 lbf = 45,038 N, throttleable between 10% and 60%.
        #[sysml::attr(default = 45038.0, unit = "N")]
        pub dps_thrust: Quantity<f64>,
        /// DPS specific impulse 311 s.
        #[sysml::attr(default = 311.0, unit = "s")]
        pub dps_isp: Quantity<f64>,
        /// DPS delta-v 8,100 ft/s = 2,469 m/s.
        #[sysml::attr(default = 2469.0, unit = "m/s")]
        pub dps_delta_v: Quantity<f64>,
        /// Silver-zinc 28-32 V batteries (count as stated in the descent-stage specification).
        #[sysml::attr(default = 4.0, dimensionless)]
        pub battery_count: f64,
    }

    /// Apollo Lunar Module ascent stage: crew cabin, APS engine, 16-thruster RCS in four quads.
    /// Provenance: Apollo Lunar Module › Specifications › Ascent stage
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct LmAscentStage {
        /// Dry mass 4,740 lb = 2,150 kg.
        #[sysml::attr(default = 2150.0, unit = "kg")]
        pub dry_mass: Quantity<f64>,
        /// Gross mass 10,300 lb = 4,672 kg.
        #[sysml::attr(default = 4672.0, unit = "kg")]
        pub gross_mass: Quantity<f64>,
        /// APS engine thrust 3,500 lbf = 15,569 N.
        #[sysml::attr(default = 15569.0, unit = "N")]
        pub aps_thrust: Quantity<f64>,
        /// APS specific impulse 311 s.
        #[sysml::attr(default = 311.0, unit = "s")]
        pub aps_isp: Quantity<f64>,
        /// APS delta-v 7,280 ft/s = 2,219 m/s.
        #[sysml::attr(default = 2219.0, unit = "m/s")]
        pub aps_delta_v: Quantity<f64>,
        /// RCS hypergolic thrusters in four quads.
        #[sysml::attr(default = 16.0, dimensionless)]
        pub rcs_thruster_count: f64,
        /// Crew size.
        #[sysml::attr(default = 2.0, dimensionless)]
        pub crew_count: f64,
    }

    /// Apollo Guidance Computer (Raytheon-manufactured; PGNCS developed by MIT Instrumentation Laboratory).
    /// Provenance: Apollo Lunar Module › History › Contract letting and construction location
    #[sysml::part]
    #[sysml::satisfy(req = AgcCycleTimeRequirement, id = "APOLLO-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloGuidanceComputer {
        /// Cycle time: TBD, no value in the source passages read so far.
        #[sysml::attr(unit = "s", tbd_value = "AGC cycle time not stated in the KB")]
        pub cycle_time: Quantity<f64>,
    }
}

/// Layer 4 (`GemmaApolloContext`): the single top-level context composing and wiring the subsystems.
#[sysml::package(name = "GemmaApolloContext")]
#[sysml::import("GemmaApolloTypes::*")]
#[sysml::import("GemmaApolloSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level Apollo 11 / Apollo 13 system context: Saturn V stack, CSM, LM and AGC.
    /// Provenance: Saturn V; Apollo command and service module; Apollo Lunar Module
    #[sysml::part]
    #[sysml::connect(
        interface = CommandLink,
        name = "instrumentUnitToSIvb",
        from = instrument_unit.cmd_out,
        to = s_ivb_stage.cmd_in
    )]
    #[sysml::connect(
        interface = StatusLink,
        name = "sIvbToInstrumentUnit",
        from = s_ivb_stage.status_out,
        to = instrument_unit.status_in
    )]
    #[derive(Debug, Clone, Copy)]
    pub struct ApolloSystem {
        #[sysml::part]
        pub s_ic_stage: SIcStage,
        #[sysml::part]
        pub s_ii_stage: SIiStage,
        #[sysml::part]
        pub s_ivb_stage: SIvbStage,
        #[sysml::part]
        pub instrument_unit: InstrumentUnit,
        #[sysml::part]
        pub command_module: CommandModule,
        #[sysml::part]
        pub service_module: ServiceModule,
        #[sysml::part]
        pub lm_descent_stage: LmDescentStage,
        #[sysml::part]
        pub lm_ascent_stage: LmAscentStage,
        #[sysml::part]
        pub guidance_computer: ApolloGuidanceComputer,
    }
}

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules (in layer
/// order) into one `sysml_ir::Model`. Emit with `--omit-std` to keep library packages out.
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
        assert!(sysml.contains("package GemmaApolloContext"));

        let audit = audit_model_with_stdlib("gemma_apollo", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "gemma_apollo audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("gemma_apollo", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn requirements_are_satisfied_by_subsystems() {
        let sysml = emit_model(&build_model());
        assert!(sysml.contains("requirement def <'APOLLO-REQ-001'> SIvbThrustRequirement"));
        assert!(sysml.contains("satisfy requirement"));
    }

    #[test]
    fn agc_gap_is_a_tbd_not_a_number() {
        let tbds = sysml_emit::collect_tbd_ledger(&build_model());
        assert_eq!(tbds.len(), 2, "{tbds:#?}");
    }
}
