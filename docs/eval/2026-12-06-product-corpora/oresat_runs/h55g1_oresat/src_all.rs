/// Layer 4 (`OresatBusContext`): the single top-level context composing the three OreSat satellites.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// OreSat product line: OreSat0 (1U), OreSat0.5 (2U) and OreSat1 (2U) built from one OreSat bus.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatProductLine {
        #[sysml::part]
        pub oresat0: OreSat0,
        #[sysml::part]
        pub oresat0_5: OreSat05,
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
/// Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat sources, with document provenance.
#[sysml::package(name = "OresatBusRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// The OreSat structure shall comply with the CubeSat Developer's Specification v13 or later.
    #[sysml::requirement(id = "REQ-BUS-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"OreSat structure is compliant to the\"")]
    #[sysml::require_constraint(min_revision <= measured_revision)]
    #[derive(Debug, Clone, Copy)]
    pub struct BusStructureReq {
        /// Source: OreSat bus subsystems (line 67): "v13 and later"
        #[sysml::attr(default = 13.0, dimensionless)]
        pub min_revision: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_revision: f64,
    }

    /// Each 1U face of the OreSat structure can carry at most a single solar module.
    #[sysml::requirement(id = "REQ-SOL-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"Each 1U face of the OreSat structure can have a single solar module\"")]
    #[sysml::require_constraint(modules_per_face <= max_modules_per_face)]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarFaceReq {
        /// Source: OreSat bus subsystems (line 67): "can have a single solar module"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub max_modules_per_face: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub modules_per_face: f64,
    }

    /// The ADCS shall control satellite pointing with reaction wheels (design count stated, no minimum).
    #[sysml::requirement(id = "REQ-ADCS-001")]
    #[sysml::rationale("Source: Attitude Control System (ACS) (line 189): \"We use 4 reaction wheels to precisely control which way OreSat is pointed\"")]
    #[sysml::tbd(
        reason = "the source states the design count (4) but no minimum requirement value",
        resolve_by = "preliminary"
    )]
    #[sysml::require_constraint(reaction_wheels >= min_reaction_wheels)]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheelReq {
        #[sysml::attr(dimensionless, tbd_value = "minimum wheel count is not stated as a requirement; the source gives only the design count of 4")]
        pub min_reaction_wheels: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub reaction_wheels: f64,
    }
}
/// Layer 3 (`OresatBusSubsystems`): one part definition per OreSat bus card or structure element, reused by all three satellites.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Structure: anodized Aluminum frame bolted together from 4 outer frames.
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[sysml::satisfy(req = BusStructureReq, id = "REQ-BUS-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Frame {}

    /// +/- Z end card: top and bottom card slots holding the deployable tri-band turnstile antenna.
    /// Provenance: THANK YOU (line 99); OreSat bus subsystems (line 67)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCard {
        /// Source: THANK YOU (line 99): "UHF @ 436.5 MHz"
        #[sysml::attr(default = 436.5e6, unit = "Hz")]
        pub uhf_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 99): "L band @ 1.265 GHz"
        #[sysml::attr(default = 1.265e9, unit = "Hz")]
        pub l_band_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 99): "L1 band @ 1.575 GHz"
        #[sysml::attr(default = 1.575e9, unit = "Hz")]
        pub l1_band_frequency: Quantity<f64>,
        #[sysml::port]
        pub rf_in: Conjugated<RfPort>,
    }

    /// +/- Z end cap: outer board that usually carries the magnetometers.
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        /// Source: Attitude Determination System (ADS) (line 147): "2x Memsic HMC3883A magnetometers are on each End Cap"
        #[sysml::part(mult = "2")]
        pub magnetometer: [Magnetometer; 2],
    }

    /// Memsic HMC3883A magnetometer.
    /// Provenance: Attitude Determination System (ADS) (line 147)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// Solar module: two GaAs cells with an on-board maximum power point tracker.
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[sysml::satisfy(req = SolarFaceReq, id = "REQ-SOL-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun"
        #[sysml::attr(default = 2.0, unit = "W")]
        pub power_full_sun: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "two 30% efficient GaAs solar cells"
        #[sysml::attr(default = 0.3, dimensionless)]
        pub cell_efficiency: f64,
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// Battery card: two independent 2S1P 18650 Li-ion packs with fuel gauging.
    /// Energy: 37 Wh converted to J (37 x 3600 = 133200 J). THANK YOU (line 99) gives 38 Wh for battery card v3.0 (2 x 2.6 Ah).
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(default = 7.2, unit = "V")]
        pub nominal_voltage: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh"
        #[sysml::attr(default = 133200.0, unit = "J")]
        pub energy_capacity: Quantity<f64>,
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// C3 onboard computer: Cortex M4 with 16 GB eMMC, watchdog, deployment circuits, UHF transceiver and L band receiver.
    /// Receivers: a primary L band receiver and a secondary UHF receiver (Provenance: 2022-10-23: Mission Update (line 175)).
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3 {
        #[sysml::port]
        pub can_out: CanPort,
        #[sysml::port]
        pub rf_out: RfPort,
    }

    /// Star tracker card: camera plus Linux processor running openstartracker.
    /// Provenance: Attitude Determination System (ADS) (line 147)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTracker {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// SDR GPS receiver card (Octavo OSD335x-SM running Linux).
    /// Provenance: THANK YOU (line 99)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct GpsCard {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// ADCS card: IMU and magnetometer read-out; drives the reaction wheels.
    /// Provenance: Attitude Control System (ACS) (line 189)
    #[sysml::part]
    #[sysml::satisfy(req = ReactionWheelReq, id = "REQ-ADCS-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct AdcsCard {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// Reaction wheel with its own motor control board.
    /// Provenance: Attitude Control System (ACS) (line 189)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// DxWiFi long-distance WiFi experiment card.
    /// Provenance: Mission 1: OreSat Live (line 1)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DxWifiCard {
        /// Source: Mission 1: OreSat Live (line 1): "Our record so far: 125 km"
        #[sysml::attr(default = 125000.0, unit = "m")]
        pub demonstrated_range: Quantity<f64>,
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// CFC sensor (short wave infrared camera), hosted under the CFC processor.
    /// Provenance: Oregon's Second Satellite! (line 49)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcSensor {}

    /// CFC processor card that controls the CFC camera and cooler, with the CFC sensor as child.
    /// Provenance: Cirrus Flux Cam mission (line 247)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcProcessor {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
        #[sysml::part]
        pub cfc_sensor: CfcSensor,
    }

    /// Diode test card (OreSat0.5 only).
    /// Provenance: OreSat0.5 cards.csv (Rows, line 3)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DiodeTest {
        #[sysml::port]
        pub can_in: Conjugated<CanPort>,
    }

    /// OreSat0 (1U): cards from the OreSat0 cards.csv. C3 processor per cards.csv is octavo; the C3 page says Cortex M4.
    /// Provenance: THANK YOU (line 99); OreSat0 cards.csv (Rows, line 3)
    #[sysml::part]
    #[sysml::connect(interface = CanLink, name = "c3ToBattery", from = c3.can_out, to = battery.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar1", from = c3.can_out, to = solar_module[0].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar2", from = c3.can_out, to = solar_module[1].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar3", from = c3.can_out, to = solar_module[2].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar4", from = c3.can_out, to = solar_module[3].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToStarTracker", from = c3.can_out, to = star_tracker.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToGps", from = c3.can_out, to = gps.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToAdcs", from = c3.can_out, to = adcs.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToDxwifi", from = c3.can_out, to = dxwifi.can_in)]
    #[sysml::connect(interface = RfLink, name = "c3ToEndCard", from = c3.rf_out, to = end_card.rf_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0 {
        /// Source: THANK YOU (line 99): "1U OreSat frame"
        #[sysml::attr(default = 1.0, dimensionless)]
        pub cubesat_size_u: f64,
        /// Source: OreSat0 (line 1): "525 km sun synchronous low earth orbit"
        #[sysml::attr(default = 525000.0, unit = "m")]
        pub orbit_altitude: Quantity<f64>,
        /// Source: 2024-08-01: Mission Update (line 185): "We're now down to 370 km"
        #[sysml::attr(default = 370000.0, unit = "m")]
        pub altitude_2024_08: Quantity<f64>,
        #[sysml::part]
        pub frame: Frame,
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub c3: C3,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part(mult = "4")]
        pub solar_module: [SolarModule; 4],
        #[sysml::part]
        pub star_tracker: StarTracker,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
    }

    /// OreSat0.5 (2U): cards from the OreSat0.5 cards.csv (solar_1..6, rw_1..4, cfc_processor with cfc_sensor, diode_test).
    /// Provenance: Oregon's Second Satellite! (line 49); OreSat0.5 cards.csv (Rows, line 3)
    #[sysml::part]
    #[sysml::connect(interface = CanLink, name = "c3ToBattery", from = c3.can_out, to = battery.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar1", from = c3.can_out, to = solar_module[0].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar2", from = c3.can_out, to = solar_module[1].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar3", from = c3.can_out, to = solar_module[2].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar4", from = c3.can_out, to = solar_module[3].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar5", from = c3.can_out, to = solar_module[4].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar6", from = c3.can_out, to = solar_module[5].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToStarTracker", from = c3.can_out, to = star_tracker.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToGps", from = c3.can_out, to = gps.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToAdcs", from = c3.can_out, to = adcs.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToDxwifi", from = c3.can_out, to = dxwifi.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel1", from = c3.can_out, to = reaction_wheel[0].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel2", from = c3.can_out, to = reaction_wheel[1].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel3", from = c3.can_out, to = reaction_wheel[2].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel4", from = c3.can_out, to = reaction_wheel[3].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToCfcProcessor", from = c3.can_out, to = cfc_processor.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToDiodeTest", from = c3.can_out, to = diode_test.can_in)]
    #[sysml::connect(interface = RfLink, name = "c3ToEndCard", from = c3.rf_out, to = end_card[0].rf_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05 {
        /// Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub cubesat_size_u: f64,
        /// Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit"
        #[sysml::attr(default = 510000.0, unit = "m")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: Frame,
        #[sysml::part(mult = "2")]
        pub end_card: [EndCard; 2],
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub c3: C3,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part(mult = "6")]
        pub solar_module: [SolarModule; 6],
        #[sysml::part]
        pub star_tracker: StarTracker,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        #[sysml::part]
        pub cfc_processor: CfcProcessor,
        #[sysml::part]
        pub diode_test: DiodeTest,
    }

    /// OreSat1 (2U, called OreSat on its page): cards from the OreSat1 cards.csv. Processors differ from OreSat0.5: battery_1, solar_1..6 and adcs run on MCXN in cards.csv.
    /// Provenance: OreSat (line 1); OreSat1 cards.csv (Rows, line 3)
    #[sysml::part]
    #[sysml::connect(interface = CanLink, name = "c3ToBattery", from = c3.can_out, to = battery.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar1", from = c3.can_out, to = solar_module[0].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar2", from = c3.can_out, to = solar_module[1].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar3", from = c3.can_out, to = solar_module[2].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar4", from = c3.can_out, to = solar_module[3].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar5", from = c3.can_out, to = solar_module[4].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar6", from = c3.can_out, to = solar_module[5].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToStarTracker", from = c3.can_out, to = star_tracker.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToGps", from = c3.can_out, to = gps.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToAdcs", from = c3.can_out, to = adcs.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToDxwifi", from = c3.can_out, to = dxwifi.can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel1", from = c3.can_out, to = reaction_wheel[0].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel2", from = c3.can_out, to = reaction_wheel[1].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel3", from = c3.can_out, to = reaction_wheel[2].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToWheel4", from = c3.can_out, to = reaction_wheel[3].can_in)]
    #[sysml::connect(interface = CanLink, name = "c3ToCfcProcessor", from = c3.can_out, to = cfc_processor.can_in)]
    #[sysml::connect(interface = RfLink, name = "c3ToEndCard", from = c3.rf_out, to = end_card[0].rf_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1 {
        /// Source: OreSat (line 1): "OreSat is a 2U CubeSat"
        #[sysml::attr(default = 2.0, dimensionless)]
        pub cubesat_size_u: f64,
        #[sysml::attr(unit = "m", tbd_value = "OreSat (line 1) gives no orbit altitude, only 'low earth orbit (LEO)'; the Mission 1 page's '400 km long selfie stick' is not an explicit orbit altitude")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: Frame,
        #[sysml::part(mult = "2")]
        pub end_card: [EndCard; 2],
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub c3: C3,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part(mult = "6")]
        pub solar_module: [SolarModule; 6],
        #[sysml::part]
        pub star_tracker: StarTracker,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        #[sysml::part]
        pub cfc_processor: CfcProcessor,
    }
}
/// Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every OreSat satellite.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// CAN frame exchanged between OreSat cards on the CAN bus (C3 is the bus source).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanFrame {
        #[sysml::attr(unit = "Hz", tbd_value = "CAN bit rate is not stated in the sources")]
        pub bit_rate: Quantity<f64>,
    }

    /// RF signal carried between the C3 radio and the end-card antenna.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "carrier is defined per radio on the parts")]
        pub carrier_frequency: Quantity<f64>,
    }

    /// Directed CAN port (source side of a CAN link).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub frame: CanFrame,
    }

    /// Directed RF port (source side of a radio link).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub signal: RfSignal,
    }

    /// Typed CAN bus link between cards.
    #[sysml::interface]
    pub struct CanLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }

    /// Typed radio link between the C3 and the end-card antenna.
    #[sysml::interface]
    pub struct RfLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
