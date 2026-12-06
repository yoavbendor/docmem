/// STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing the OreSat product line.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level OreSat product line context: the three satellites built from the shared card bus.
    #[sysml::part]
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
/// STEP 2 of 4 — Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat sources.
#[sysml::package(name = "OresatBusRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// OreSat0 flies to test all critical subsystems; the source gives no count of them.
    #[sysml::requirement(id = "OREBUS-REQ-001")]
    #[sysml::rationale("Source: OreSat0 (line 1): \"sole purpose to test all of our critical subsystems\"")]
    #[sysml::tbd(reason = "the source gives no count of critical subsystems to test", resolve_by = "preliminary")]
    #[sysml::require_constraint(tested_subsystems >= required_subsystems)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatHeritageReq {
        #[sysml::attr(dimensionless, tbd_value = "no count of critical subsystems is stated in the source")]
        pub required_subsystems: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub tested_subsystems: f64,
    }

    /// OreSat structure is compliant with the CubeSat Developer's Specification, v13 and later.
    #[sysml::requirement(id = "OREBUS-REQ-002")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 89): \"v13 and later\"")]
    #[sysml::require_constraint(measured_revision >= spec_revision)]
    #[derive(Debug, Clone, Copy)]
    pub struct StructureComplianceReq {
        /// Source: OreSat bus subsystems (line 89): "v13 and later"
        #[sysml::attr(dimensionless, default = 13.0)]
        pub spec_revision: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_revision: f64,
    }

    /// OreSat0.5 is a technology demonstration of two primary systems (ADCS and the CFC SWIR sensor).
    #[sysml::requirement(id = "OREBUS-REQ-003")]
    #[sysml::rationale("Source: Oregon's Second Satellite! (line 49): \"technology demonstration for two of our primary systems\"")]
    #[sysml::require_constraint(demonstrated_systems >= demo_systems)]
    #[derive(Debug, Clone, Copy)]
    pub struct TechDemoReq {
        /// Source: Oregon's Second Satellite! (line 49): "technology demonstration for two of our primary systems"
        #[sysml::attr(dimensionless, default = 2.0)]
        pub demo_systems: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub demonstrated_systems: f64,
    }
}
/// STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): card blueprints (defined once, reused) and the three satellites.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// OreSat bus structure (aluminum card-cage frames, shared by all three satellites).
    #[sysml::part]
    #[sysml::satisfy(req = StructureComplianceReq, id = "OREBUS-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatFrame {}

    /// C3 onboard computer card (ARM Cortex M4 with UHF transceiver and L band receiver).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Card {
        /// Source: OreSat bus subsystems (line 89): "16 GB eMMC memory"
        #[sysml::attr(unit = "GB", custom_unit = "gigabyte: not an SI base unit", default = 16.0)]
        pub storage: Quantity<f64>,
        #[sysml::port]
        pub can_out: CanPort,
        #[sysml::port]
        pub uhf_out: RfPort,
    }

    /// Battery card (two independent 2S1P packs of 18650 cells).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 89): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(unit = "V", default = 7.2)]
        pub nominal_voltage: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 89): "5.2 Ah = 37 Wh"
        #[sysml::attr(unit = "Wh", custom_unit = "watt-hour: not an SI base unit", default = 37.0)]
        pub energy: Quantity<f64>,
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// Solar module (one per 1U face; GaAs cells with on-board MPPT).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 89): "We get about 2 watts/module in full sun."
        #[sysml::attr(unit = "W", default = 2.0)]
        pub power_full_sun: Quantity<f64>,
    }

    /// Star tracker card (ON Semi AR0134 camera running openstartracker).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTrackerCard {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// SDR GPS receiver card (Maxim MAX2771 SDR GPS IC).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct GpsCard {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// ACS card (6 DOF IMU and magnetometer circuitry; drives the magnetorquers).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AdcsCard {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// Reaction wheel with its custom motor-control board.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheelCard {}

    /// DxWiFi long-distance WiFi experiment card (Atheros AR9271 with Qorvo power amp).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DxWifiCard {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// CFC processor card (controls the Cirrus Flux Camera and its cooler).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcProcessorCard {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// CFC SWIR sensor (short wave infrared camera).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcSensorCard {}

    /// Diode test card (OreSat0.5 only, per its cards.csv).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DiodeTestCard {}

    /// +Z end card: deployable tri-band turnstile antenna. Listed for OreSat0 only.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCard {
        /// Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 436500000.0)]
        pub uhf_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 1265000000.0)]
        pub l_band_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 1575000000.0)]
        pub l1_frequency: Quantity<f64>,
        #[sysml::port]
        pub uhf_in: Conjugated<RfPort>,
    }

    /// +Z / -Z end cap (two HMC3883A magnetometers each). Listed for OreSat0 only.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {}

    /// Attitude determination and control group of the 2U satellites: ADCS card, star tracker, GPS and four reaction wheels.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AttitudeSystem {
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub star_tracker: StarTrackerCard,
        #[sysml::part]
        pub gps: GpsCard,
        /// Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels"
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheelCard; 4],
    }

    /// CFC payload group (processor and SWIR sensor).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcPayload {
        #[sysml::part]
        pub cfc_processor: CfcProcessorCard,
        #[sysml::part]
        pub cfc_sensor: CfcSensorCard,
    }

    /// Common base of the OreSat satellites (one per product). Altitude and form factor vary by satellite.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatSatellite {
        #[sysml::attr(unit = "m", tbd_value = "varies by satellite; each satellite redefines it")]
        pub altitude: Quantity<f64>,
        #[sysml::attr(dimensionless, tbd_value = "varies by satellite; each satellite redefines it")]
        pub form_factor_u: f64,
    }

    /// OreSat0: 1U satellite (no reaction wheels or CFC on its cards.csv).
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::satisfy(req = OresatHeritageReq, id = "OREBUS-REQ-001")]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can_out, to = battery.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAdcs", from = c3.can_out, to = adcs.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToStarTracker", from = c3.can_out, to = star_tracker.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToGps", from = c3.can_out, to = gps.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWifi", from = c3.can_out, to = dxwifi.can_in)]
    #[sysml::connect(interface = RadioLink, name = "c3ToEndCardUhf", from = c3.uhf_out, to = end_card.uhf_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0 {
        /// Source: OreSat0 (line 1): "It was launched to a 525 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "altitude", unit = "m", default = 525000.0)]
        pub altitude: Quantity<f64>,
        /// Source: OreSat0 (line 1): "a 1U CubeSat"
        #[sysml::attr(redefines = "formFactorU", dimensionless, default = 1.0)]
        pub form_factor_u: f64,
        #[sysml::part]
        pub frame: OresatFrame,
        #[sysml::part]
        pub c3: C3Card,
        /// Source: OreSat bus subsystems (line 89): "Each 1U face of the OreSat structure can have a single solar module."
        #[sysml::part(mult = "4")]
        pub solar: [SolarModule; 4],
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub star_tracker: StarTrackerCard,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part]
        pub end_cap: EndCap,
    }

    /// OreSat0.5: 2U satellite (technology demonstration of ADCS and CFC).
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::satisfy(req = TechDemoReq, id = "OREBUS-REQ-003")]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can_out, to = battery.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWifi", from = c3.can_out, to = dxwifi.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAdcs", from = c3.can_out, to = attitude.adcs.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToStarTracker", from = c3.can_out, to = attitude.star_tracker.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToGps", from = c3.can_out, to = attitude.gps.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfcProcessor", from = c3.can_out, to = cfc.cfc_processor.can_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05 {
        /// Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "altitude", unit = "m", default = 510000.0)]
        pub altitude: Quantity<f64>,
        /// Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(redefines = "formFactorU", dimensionless, default = 2.0)]
        pub form_factor_u: f64,
        #[sysml::part]
        pub frame: OresatFrame,
        #[sysml::part]
        pub c3: C3Card,
        /// Source: Rows (line 21): "solar_6" (OreSat0.5 cards.csv lists solar_1..solar_6)
        #[sysml::part(mult = "6")]
        pub solar: [SolarModule; 6],
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part]
        pub attitude: AttitudeSystem,
        #[sysml::part]
        pub cfc: CfcPayload,
        #[sysml::part]
        pub diode_test: DiodeTestCard,
    }

    /// OreSat1: 2U flagship satellite (called 'OreSat' on its page). Altitude is not stated in the sources.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can_out, to = battery.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWifi", from = c3.can_out, to = dxwifi.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAdcs", from = c3.can_out, to = attitude.adcs.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToStarTracker", from = c3.can_out, to = attitude.star_tracker.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToGps", from = c3.can_out, to = attitude.gps.can_in)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfcProcessor", from = c3.can_out, to = cfc.cfc_processor.can_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1 {
        #[sysml::attr(redefines = "altitude", unit = "m", tbd_value = "OreSat1 orbit altitude is not stated in the sources")]
        pub altitude: Quantity<f64>,
        /// Source: Bringing Space to oregon (line 49): "OreSat is a 2U CubeSat"
        #[sysml::attr(redefines = "formFactorU", dimensionless, default = 2.0)]
        pub form_factor_u: f64,
        #[sysml::part]
        pub frame: OresatFrame,
        #[sysml::part]
        pub c3: C3Card,
        /// Source: Rows (line 21): "solar_6" (OreSat1 cards.csv lists solar_1..solar_6)
        #[sysml::part(mult = "6")]
        pub solar: [SolarModule; 6],
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part]
        pub attitude: AttitudeSystem,
        #[sysml::part]
        pub cfc: CfcPayload,
    }
}
/// STEP 1 of 4 — Layer 1 (`OresatBusTypes`): ports, items and bus interfaces shared by every OreSat card.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Abstract parent of the OreSat bus channels (CAN data bus and radio links).
    #[sysml::interface(abstract)]
    pub struct OresatBusChannel {}

    /// Payload carried on the CAN bus between OreSat cards.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "CAN bitrate is not stated in the sources")]
        pub bitrate: Quantity<f64>,
    }

    /// Payload carried on a radio link (carrier frequency).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "carrier frequency is set per link and not stated in the sources")]
        pub carrier: Quantity<f64>,
    }

    /// CAN bus port (one per card on the data bus).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub frame: CanSignal,
    }

    /// Radio port (UHF / L band links to the deployable antenna).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub signal: RfSignal,
    }

    /// CAN bus link between cards.
    #[sysml::interface]
    #[sysml::specializes(OresatBusChannel)]
    pub struct CanBusLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }

    /// Radio link from the C3 transceiver to the deployable antenna.
    #[sysml::interface]
    #[sysml::specializes(OresatBusChannel)]
    pub struct RadioLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
