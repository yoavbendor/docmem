/// STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing and wiring
/// the subsystems. Finish here, then run `cargo test` + emit + `rsysdsl audit` + `rsysdsl lint`.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusRequirements::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::requirements::*;
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level OreSat product line: the three named satellites.
    #[sysml::part]
    #[sysml::satisfy(req = ScalableStructureReq, id = "OSB-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatBusSystem {
        #[sysml::part]
        pub oresat0: OreSat0,
        #[sysml::part]
        pub oresat05: OreSat05,
        #[sysml::part]
        pub oresat1: OreSat1,
    }
}
//! `OresatBus` system model, scaffolded by `rsysdsl new`.
//!
//! Layered structure (keep it this way as the model grows):
//! 1. `OresatBusTypes`        - payload items, ports, interfaces (the "arrows").
//! 2. `OresatBusRequirements` - requirements with document provenance.
//! 3. `OresatBusSubsystems`   - reusable part definitions (the "boxes"); each realizing part
//!    carries `#[sysml::satisfy(...)]` for the requirements it meets.
//! 4. `OresatBusContext`      - ONE top-level context part composing subsystems with `#[sysml::connect]`.
//!
//! A package may only use elements from packages listed above it. Using types (ports, items)
//! needs `#[sysml::import("<Package>::*")]` (SysML side) AND `use super::<module>::*;` (Rust side);
//! `#[sysml::satisfy]` of a requirement in another package needs only the Rust `use`.
//!
//! Verify after every change (`rsysdsl` = `cargo install --path crates/sysml-cli` in the rsysdsl
//! repo, or run it there as `cargo run -q -p sysml-cli -- ...`):
//! ```text
//! cargo test            # run inside this crate's directory
//! cargo run -q --bin emit-oresat-bus -- -o target/oresat_bus.sysml --omit-std
//! rsysdsl audit --files target/oresat_bus.sysml --stdlib --strict --pretty
//! rsysdsl lint --files target/oresat_bus.sysml --strict --format markdown
//! rsysdsl tbd --files target/oresat_bus.sysml --format markdown
//! ```
//!
//! Gaps in the source are TBDs, never invented values: `tbd_value = "reason"` (value not
//! given), `tbd_unit = "reason"` (unit not given), `#[sysml::tbd(reason = "...")]` (element
//! open), `#[sysml::connect(tbd = "reason", ...)]` (link whose protocol is open). Each is
//! emitted as `@TBD`, listed by `rsysdsl tbd`, and must be resolved by its `resolve_by` phase
//! (`rsysdsl audit --maturity <phase> --strict`).

//! Split layout: each package lives in its own file (`src/types.rs`, `src/requirements.rs`,
//! `src/subsystems.rs`, `src/context.rs`); edit those, not this file. Every attribute
//! with a value needs a `/// Source: <doc> › <section> (line N): "quote"` line.

use sysml_dsl::prelude::*;

include!("types.rs");

include!("requirements.rs");

include!("subsystems.rs");

include!("context.rs");

/// Assemble the sysml-std library packages plus all `#[sysml::package]` modules (in layer
/// order) into one `sysml_ir::Model`. Specialize sysml-std bases (`use sysml_std::prelude::*;`
/// and `#[sysml::import("SysmlStdPower::*")]` etc.) instead of reinventing them; emit with
/// `--omit-std` to keep the library packages out of the `.sysml` file.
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
        assert!(sysml.contains("package OresatBusContext"));

        let audit = audit_model_with_stdlib("oresat_bus", &model, None, None, true);
        assert!(audit.stdlib_loaded, "OMG sysml.library must be loaded");
        assert!(
            audit.ok && audit.validation_errors == 0 && audit.validation_warnings == 0,
            "oresat_bus audit failed: {audit:#?}\n--- SYSML ---\n{sysml}"
        );
    }

    #[test]
    fn model_is_lint_clean() {
        let report = lint_model("oresat_bus", &build_model());
        assert!(report.clean, "lint findings: {:#?}", report.findings);
    }

    #[test]
    fn every_tbd_has_a_reason() {
        for t in sysml_emit::collect_tbd_ledger(&build_model()) {
            assert!(!t.reason.trim().is_empty(), "TBD without a reason: {t:#?}");
        }
    }
}
/// STEP 2 of 4 — Layer 2 (`OresatBusRequirements`): requirements with explicit document provenance.
/// Edit THIS module second, then run `cargo test` before moving to STEP 3.
#[sysml::package(name = "OresatBusRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// Bus structure scalability limit (1U to 3U), stated in the OreSat bus subsystems page.
    #[sysml::requirement(id = "OSB-REQ-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 89): \"can be scaled from 1U to 3U\"")]
    #[sysml::require_constraint(measured_units <= max_units)]
    #[derive(Debug, Clone, Copy)]
    pub struct ScalableStructureReq {
        /// Source: OreSat bus subsystems (line 89): "can be scaled from 1U to 3U"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub max_units: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_units: f64,
    }
}
/// STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable subsystem blueprints (`part def`),
/// typed by layer-1 ports. Run `cargo test` before STEP 4.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Solar module on one 1U face of the structure.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 89): "We get about 2 watts/module in full sun"
        #[sysml::attr(unit = "W", default = 2.0)]
        pub max_power: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 89): "Each module has two 30% efficient GaAs solar cells"
        #[sysml::attr(dimensionless, default = 0.30)]
        pub cell_efficiency: f64,
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// Battery card with two independent battery packs.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 89): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(unit = "V", default = 7.2)]
        pub nominal_voltage: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 89): "at 5.2 Ah = 37 Wh". Converted: 37 Wh x 3600 s/h = 133200 J.
        #[sysml::attr(unit = "J", default = 133200.0)]
        pub energy: Quantity<f64>,
        #[sysml::port]
        pub power_out: PowerPort,
    }

    /// C3 onboard computer card.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Computer {
        #[sysml::port]
        pub power_in: Conjugated<PowerPort>,
        #[sysml::port]
        pub can_bus: DataPort,
        #[sysml::port]
        pub rf_out: RfPort,
    }

    /// Attitude control system card.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AdcsCard {
        #[sysml::port]
        pub can_bus: Conjugated<DataPort>,
        /// Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels"
        #[sysml::part(mult = "4")]
        pub reaction_wheels: [ReactionWheel; 4],
        /// Source: Attitude Control System (ACS) (line 189): "using our 3 magnetorquers"
        #[sysml::part(mult = "3")]
        pub magnetorquers: [Magnetorquer; 3],
    }

    /// Reaction wheel.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {}

    /// Magnetorquer.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetorquer {}

    /// Magnetometer.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// End cap board on the +Z and -Z faces.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        /// Source: Attitude Determination System (ADS) (line 147): "2x Memsic HMC3883A magnetometers are on each End Cap"
        #[sysml::part(mult = "2")]
        pub magnetometers: [Magnetometer; 2],
    }

    /// Star tracker card.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTracker {}

    /// Software-defined radio GPS receiver.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SdrGpsReceiver {}

    /// Deployable tri-band turnstile antenna.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TurnstileAntenna {
        #[sysml::port]
        pub rf: Conjugated<RfPort>,
    }

    /// Helical (high gain) antenna on the +Z face.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct HelicalAntenna {
        #[sysml::port]
        pub rf: Conjugated<RfPort>,
    }

    /// Cirrus Flux Camera (short wave infrared).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CirrusFluxCamera {}

    /// OreSat Live camera with Schmidt-Cassegrain lens.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatLiveCamera {}

    /// Shared bus platform: the parts every OreSat unit is built from.
    #[sysml::part(abstract)]
    #[sysml::connect(interface = PowerLink, name = "batteryToC3", from = battery.power_out, to = c3.power_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatBusPlatform {
        #[sysml::attr(dimensionless, tbd_value = "varies by variant")]
        pub form_factor_units: f64,
        #[sysml::attr(unit = "m", tbd_value = "varies by variant")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub c3: C3Computer,
        /// Source: OreSat bus subsystems (line 89): "fit on the very outer surface of the + Z and - Z sides of the satellite"
        #[sysml::part(mult = "2")]
        pub end_caps: [EndCap; 2],
    }

    /// OreSat0: 1U CubeSat, flight heritage unit.
    #[sysml::part]
    #[sysml::specializes(OresatBusPlatform)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0 {
        /// Source: OreSat0 (line 1): "a 1U CubeSat that provides"
        #[sysml::attr(redefines = "formFactorUnits", dimensionless, default = 1.0)]
        pub form_factor_units: f64,
        /// Source: OreSat0 (line 1): "525 km sun synchronous low earth orbit". Converted: 525 km = 525000 m.
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 525000.0)]
        pub orbit_altitude: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 89): "That's 4 boards for a 1U"
        #[sysml::part(mult = "4")]
        pub solar_modules: [SolarModule; 4],
        #[sysml::part]
        pub star_tracker: StarTracker,
        #[sysml::part]
        pub gps: SdrGpsReceiver,
        /// Source: OreSat bus subsystems (line 89): "These are the turnstile antennas that will be used on the OreSat0"
        #[sysml::part]
        pub turnstile_antenna: TurnstileAntenna,
    }

    /// OreSat0.5: 2U CubeSat ADCS and CFC technology demonstration.
    #[sysml::part]
    #[sysml::specializes(OresatBusPlatform)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05 {
        /// Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(redefines = "formFactorUnits", dimensionless, default = 2.0)]
        pub form_factor_units: f64,
        /// Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit". Converted: 510 km = 510000 m.
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 510000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub cfc: CirrusFluxCamera,
    }

    /// OreSat1: 2U CubeSat, original flagship satellite.
    #[sysml::part]
    #[sysml::specializes(OresatBusPlatform)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1 {
        /// Source: OreSat (line 1): "OreSat is a 2U CubeSat"
        #[sysml::attr(redefines = "formFactorUnits", dimensionless, default = 2.0)]
        pub form_factor_units: f64,
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", tbd_value = "no altitude stated for OreSat1 in the sources")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub helical_antenna: HelicalAntenna,
        #[sysml::part]
        pub live_camera: OreSatLiveCamera,
        #[sysml::part]
        pub cfc: CirrusFluxCamera,
    }
}
/// STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
/// Edit THIS module first, then run `cargo test` before moving to STEP 2.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Electrical power carried over the OreSat backplane power domain.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerSignal {
        #[sysml::attr(unit = "W", tbd_value = "no backplane power level stated in the sources")]
        pub power: Quantity<f64>,
    }

    /// Data carried over the OreSat CAN bus.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DataSignal {
        #[sysml::attr(tbd_unit = "no CAN message unit stated in the sources", tbd_value = "no CAN message size or rate stated in the sources")]
        pub message: Quantity<f64>,
    }

    /// RF signal carried over the OreSat backplane (UHF, L band, GPS).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "no carrier frequency stated in the sources (UHF downlink and L band uplink named only)")]
        pub frequency: Quantity<f64>,
    }

    /// Directed power port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct PowerPort {
        #[sysml::out_item]
        pub power: PowerSignal,
    }

    /// Directed CAN data port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct DataPort {
        #[sysml::out_item]
        pub data: DataSignal,
    }

    /// Directed RF port.
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub rf: RfSignal,
    }

    /// Abstract parent of the OreSat bus backplane channels.
    #[sysml::interface(abstract)]
    pub struct OresatBusChannel {}

    /// Backplane power link.
    #[sysml::specializes(OresatBusChannel)]
    #[sysml::interface]
    pub struct PowerLink {
        #[sysml::end]
        pub source: PowerPort,
        #[sysml::end]
        pub sink: Conjugated<PowerPort>,
    }

    /// Backplane CAN data link.
    #[sysml::specializes(OresatBusChannel)]
    #[sysml::interface]
    pub struct CanDataLink {
        #[sysml::end]
        pub source: DataPort,
        #[sysml::end]
        pub sink: Conjugated<DataPort>,
    }

    /// Backplane RF link.
    #[sysml::specializes(OresatBusChannel)]
    #[sysml::interface]
    pub struct RfLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
