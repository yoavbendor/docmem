/// STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing the three satellites.
/// Finish here, then run `cargo test` + emit + `rsysdsl audit` + `rsysdsl lint`.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusSubsystems::*")]
#[sysml::import("OresatBusRequirements::*")]
pub mod context {
    use super::requirements::*;
    use super::subsystems::*;
    use super::*;

    /// Top-level OreSat product line: the three satellites built from the shared card bus.
    #[sysml::part]
    #[sysml::satisfy(req = FrameStandardReq, id = "REQ-OBUS-001")]
    #[sysml::satisfy(req = FrameScalingReq, id = "REQ-OBUS-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatProductLine {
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

    /// The OreSat structure is compliant to the CubeSat Developer's Specification v13 and later.
    #[sysml::requirement(id = "REQ-OBUS-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): 'OreSat structure is compliant to the CubeSat Developer's Specification v13 and later.'")]
    #[sysml::require_constraint(min_spec_revision <= spec_revision)]
    #[derive(Debug, Clone, Copy)]
    pub struct FrameStandardReq {
        /// Source: OreSat bus subsystems (line 67): "v13 and later"
        #[sysml::attr(dimensionless, default = 13.0)]
        pub min_spec_revision: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub spec_revision: Quantity<f64>,
    }

    /// The bus structure can be scaled from 1U to 3U.
    #[sysml::requirement(id = "REQ-OBUS-002")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): 'can be scaled from 1U to 3U'")]
    #[sysml::require_constraint(frame_units <= max_frame_units)]
    #[derive(Debug, Clone, Copy)]
    pub struct FrameScalingReq {
        /// Source: OreSat bus subsystems (line 67): "can be scaled from 1U to 3U"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub max_frame_units: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub frame_units: Quantity<f64>,
    }
}
/// STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable subsystem blueprints (`part def`),
/// typed by layer-1 ports. Run `cargo test` before STEP 4.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::types::*;
    use super::*;

    /// Shared bus frame: four anodized aluminum frames bolted together (1U to 3U scalable).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatFrame {
        #[sysml::attr(dimensionless, tbd_value = "frame size in U is set per satellite (1U or 2U)")]
        pub frame_units: Quantity<f64>,
    }

    /// 1U frame (OreSat0).
    #[sysml::part]
    #[sysml::specializes(OresatFrame)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatFrame1U {
        /// Source: OreSat0 › Flight Heritage, we want it (line 57): "a 1U CubeSat"
        #[sysml::attr(redefines = "frameUnits", dimensionless, default = 1.0)]
        pub frame_units: Quantity<f64>,
    }

    /// 2U frame (OreSat0.5 and OreSat1).
    #[sysml::part]
    #[sysml::specializes(OresatFrame)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatFrame2U {
        /// Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(redefines = "frameUnits", dimensionless, default = 2.0)]
        pub frame_units: Quantity<f64>,
    }

    /// Solar module on one structure face (two GaAs cells, MPPT, telemetry).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 67): "Each module has two 30% efficient GaAs solar cells"
        #[sysml::attr(dimensionless, default = 0.30)]
        pub efficiency: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun."
        #[sysml::attr(unit = "W", default = 2.0)]
        pub power_full_sun: Quantity<f64>,
    }

    /// Battery card with two independent 2S1P 18650 packs, fuel gauging and battery disconnect.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(unit = "V", default = 7.2)]
        pub nominal_voltage: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh" (37 Wh = 133200 J)
        #[sysml::attr(unit = "J", default = 133200.0)]
        pub capacity: Quantity<f64>,
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// C3 onboard computer: Cortex-M4 class MCU, UHF transceiver, L band receiver, power domain controller.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Computer {
        #[sysml::port]
        pub can: CanPort,
        #[sysml::port]
        pub uhf_tx: RfPort,
        #[sysml::port]
        pub lband_rx: Conjugated<RfPort>,
    }

    /// Deployable tri-band turnstile antenna (UHF, L band, L1 band).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TurnstileAntenna {
        /// Source: THANK YOU (line 99): "UHF @ 436.5 MHz" (436.5 MHz = 436500000 Hz)
        #[sysml::attr(unit = "Hz", default = 436500000.0)]
        pub uhf_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 99): "L band @ 1.265 GHz" (1.265 GHz = 1265000000 Hz)
        #[sysml::attr(unit = "Hz", default = 1265000000.0)]
        pub l_band_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 99): "L1 band @ 1.575 GHz" (1.575 GHz = 1575000000 Hz)
        #[sysml::attr(unit = "Hz", default = 1575000000.0)]
        pub l1_frequency: Quantity<f64>,
    }

    /// End card (top or bottom card slot): holds the deployable antenna, joins solar modules and end caps.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
        #[sysml::port]
        pub antenna_rf: Conjugated<RfPort>,
        #[sysml::part]
        pub turnstile: TurnstileAntenna,
    }

    /// HMC3883A magnetometer.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// +Z or -Z end cap board carrying two magnetometers.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        #[sysml::part(mult = "2")]
        pub magnetometer: [Magnetometer; 2],
    }

    /// Star tracker card: ON Semi AR0134 camera, openstartracker software.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTracker {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Attitude control (ACS) card: IMU and magnetometer readout.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AcsCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Reaction wheel with its custom motor driver board.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {}

    /// Magnetorquer coil used to push against the Earth's magnetic field.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetorquer {}

    /// SDR GPS receiver card (Maxim MAX2771 raw IQ collection).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct GpsReceiver {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// DxWiFi long-distance WiFi card (Atheros AR9271 with Qorvo power amplifier).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DxWifiCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Cirrus Flux Camera control card (camera and cooler); the CFC flies two of them.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcControlCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Short wave infrared camera of the Cirrus Flux Camera.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SwirCamera {}

    /// OreSat Live camera with Schmidt-Cassegrain lens (first prototypes).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatLiveCamera {}

    /// Helical high-gain antenna on the +Z face (narrow beam, high data rate video).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct HelicalAntenna {}

    /// Shared OreSat satellite class: each satellite is a variant that redefines the orbit altitude.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatSatellite {
        #[sysml::attr(unit = "m", tbd_value = "orbit altitude is set per satellite; not stated for OreSat1 in sources")]
        pub orbit_altitude: Quantity<f64>,
    }

    /// OreSat0 (1U): solar, battery, C3, end cards, end caps, star tracker, ACS, GPS and DxWiFi cards.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can, to = battery.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAcs", from = c3.can, to = acs.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToStarTracker", from = c3.can, to = star_tracker.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToGps", from = c3.can, to = gps.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWifi", from = c3.can, to = dxwifi.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToEndCard", from = c3.can, to = end_card.can)]
    #[sysml::connect(interface = UhfDownlinkLink, name = "c3UhfToEndCardAntenna", from = c3.uhf_tx, to = end_card.antenna_rf)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0 {
        /// Source: OreSat0 › Flight Heritage, we want it (line 57): "525 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 525000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: OresatFrame1U,
        #[sysml::part(mult = "4")]
        pub solar_module: [SolarModule; 4],
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub c3: C3Computer,
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub star_tracker: StarTracker,
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part]
        pub gps: GpsReceiver,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
    }

    /// OreSat0.5 (2U): ADCS technology demonstration and the CFC SWIR sensor.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05 {
        /// Source: Oregon's Second Satellite! (line 49): "510 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 510000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: OresatFrame2U,
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        #[sysml::part(mult = "3")]
        pub magnetorquer: [Magnetorquer; 3],
        #[sysml::part(mult = "2")]
        pub cfc_control: [CfcControlCard; 2],
        #[sysml::part]
        pub swir_camera: SwirCamera,
    }

    /// OreSat1 (2U): C3 computer, Mission 1 OreSat Live (DxWiFi, helical antenna, camera) and Mission 2 CFC.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWifi", from = c3.can, to = dxwifi.can)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1 {
        #[sysml::part]
        pub frame: OresatFrame2U,
        #[sysml::part]
        pub c3: C3Computer,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part]
        pub helical_antenna: HelicalAntenna,
        #[sysml::part]
        pub live_camera: OreSatLiveCamera,
        #[sysml::part(mult = "2")]
        pub cfc_control: [CfcControlCard; 2],
        #[sysml::part]
        pub swir_camera: SwirCamera,
    }
}
/// STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
/// Edit THIS module first, then run `cargo test` before moving to STEP 2.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Abstract parent of every OreSat bus link (CAN backplane and radio links).
    #[sysml::interface(abstract)]
    pub struct OresatBusChannel {}

    /// CAN frame exchanged between cards over the backplane CAN bus.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanFrame {
        #[sysml::attr(tbd_unit = "frame format not stated in source", tbd_value = "skeleton: CAN frame content")]
        pub frame: Quantity<f64>,
    }

    /// Radio signal carried on an RF link (UHF downlink or L band).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(tbd_unit = "modulation not stated in source", tbd_value = "skeleton: RF signal content")]
        pub signal: Quantity<f64>,
    }

    /// CAN bus port of a card (out direction on the controller, conjugated on the cards).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub frame: CanFrame,
    }

    /// RF port of a radio (transmit side is out, receive side is conjugated).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub signal: RfSignal,
    }

    /// CAN link between the C3 computer and a card.
    #[sysml::interface]
    #[sysml::specializes(OresatBusChannel)]
    pub struct CanBusLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }

    /// UHF downlink from the C3 radio to a turnstile antenna.
    #[sysml::interface]
    #[sysml::specializes(OresatBusChannel)]
    pub struct UhfDownlinkLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
