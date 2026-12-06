/// Layer 4 (`OresatBusContext`): the single top-level context composing the OreSat product line.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level OreSat product line: one modular card bus, three satellites.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatProductLine {
        #[sysml::part]
        pub oresat0: Oresat0,
        #[sysml::part]
        pub oresat05: Oresat05,
        #[sysml::part]
        pub oresat1: Oresat1,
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
/// Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat sources.
#[sysml::package(name = "OresatBusRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// CubeSat structure compliance.
    #[sysml::requirement(id = "OSAT-REQ-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"OreSat structure is compliant to the\" CubeSat Developer's Specification \"v13 and later.\"")]
    #[sysml::require_constraint(actual_spec_version >= min_spec_version)]
    #[derive(Debug, Clone, Copy)]
    pub struct CubeSatStructureReq {
        /// Source: OreSat bus subsystems (line 67): "OreSat structure is compliant to the" ... "v13 and later"
        #[sysml::attr(dimensionless, default = 13.0)]
        pub min_spec_version: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub actual_spec_version: Quantity<f64>,
    }

    /// Solar module count per 1U face.
    #[sysml::requirement(id = "OSAT-REQ-002")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"Each 1U face of the OreSat structure can have a single solar module. That's 4 boards for a 1U\"")]
    #[sysml::require_constraint(actual_solar_modules <= max_solar_modules)]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModuleLimitReq {
        /// Source: OreSat bus subsystems (line 67): "That's 4 boards for a 1U, and up to 12 for a 3U."
        #[sysml::attr(dimensionless, default = 4.0)]
        pub max_solar_modules: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub actual_solar_modules: Quantity<f64>,
    }

    /// Battery card capacity (stated per card, two packs).
    #[sysml::requirement(id = "OSAT-REQ-003")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"at 5.2 Ah = 37 Wh\"")]
    #[sysml::require_constraint(actual_card_capacity >= min_card_capacity)]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCapacityReq {
        /// Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh"
        #[sysml::attr(unit = "A*h", custom_unit = "amp-hour: battery capacity as stated by the source", default = 5.2)]
        pub min_card_capacity: Quantity<f64>,
        #[sysml::attr(unit = "A*h", custom_unit = "amp-hour: battery capacity as stated by the source", evidence)]
        pub actual_card_capacity: Quantity<f64>,
    }
}
/// Layer 3 (`OresatBusSubsystems`): one part definition per card, antenna, frame and sensor.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusRequirements::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// C3 onboard computer card: CAN master, UHF transceiver (STM32F439 per OreSat0 page).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Computer {
        #[sysml::port]
        pub can: CanPort,
        #[sysml::port]
        pub uhf_radio: RfPort,
    }

    /// One 2S1P battery pack of 18650 Li-ion cells.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryPack {
        /// Source: THANK YOU (line 126): "2x 2S1P packs of 18650 Li Ion cells (2x 7.2Vnom @ 2.6 Ah = 38 Wh of storage)"
        #[sysml::attr(unit = "V", default = 7.2)]
        pub nominal_voltage: Quantity<f64>,
        /// Source: THANK YOU (line 126): "2x 7.2Vnom @ 2.6 Ah = 38 Wh of storage" (2.6 Ah per pack; the card's 5.2 Ah total is the sum of its two packs)
        #[sysml::attr(unit = "A*h", custom_unit = "amp-hour: battery capacity as stated by the source", default = 2.6)]
        pub capacity: Quantity<f64>,
    }

    /// Battery card: two independent battery packs, fuel gauging, inhibit and disconnect switches.
    #[sysml::part]
    #[sysml::satisfy(req = BatteryCapacityReq, id = "OSAT-REQ-003")]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 67): "Each battery card has two independent battery packs on it."
        #[sysml::part(mult = "2")]
        pub pack: [BatteryPack; 2],
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Solar module: two GaAs cells with an on-board MPPT.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun."
        #[sysml::attr(unit = "W", default = 2.0)]
        pub sun_power: Quantity<f64>,
    }

    /// Deployable tri-band turnstile antenna.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TurnstileAntenna {
        /// Source: THANK YOU (line 126): "Deployable tri-band turnstile antenna (UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz)" (436.5 MHz converted to Hz)
        #[sysml::attr(unit = "Hz", default = 436500000.0)]
        pub uhf_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "L band @ 1.265 GHz" (1.265 GHz converted to Hz)
        #[sysml::attr(unit = "Hz", default = 1265000000.0)]
        pub l_band_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "L1 band @ 1.575 GHz" (1.575 GHz converted to Hz)
        #[sysml::attr(unit = "Hz", default = 1575000000.0)]
        pub l1_frequency: Quantity<f64>,
    }

    /// End card (top or bottom card slot): holds the deployable antenna.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
        #[sysml::port]
        pub rf_in: Conjugated<RfPort>,
        #[sysml::part]
        pub antenna: TurnstileAntenna,
    }

    /// Magnetometer (HMC3883A).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// End cap on the +Z or -Z face, carrying two magnetometers.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        /// Source: THANK YOU (line 126): "2x HMC3883A magnetometers."
        #[sysml::part(mult = "2")]
        pub magnetometer: [Magnetometer; 2],
    }

    /// Star tracker card (ON Semi AR0134 camera, Linux processor).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTrackerCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// ADCS card: IMU and magnetometer interface.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AcsCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Reaction wheel.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {}

    /// Magnetorquer coil.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetorquer {}

    /// SDR GPS card (MAX2771 raw-IQ receiver, SkyTraq Venus 0838).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SdrGpsCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// DxWiFi card (long-distance WiFi, Atheros AR9271 radio, S band PA).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DxWifiCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Cirrus Flux Camera SWIR sensor.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcSensor {}

    /// CFC card that controls the camera and cooler.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcProcessorCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// High-gain helical antenna on the +Z face.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct HelicalAntenna {}

    /// OreSat Live camera payload with Schmidt-Cassegrain lens.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatLiveCamera {}

    /// Aluminum card-cage frame (abstract: size set by each variant).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatFrame {
        #[sysml::attr(dimensionless, tbd_value = "abstract base: each variant sets its own U size")]
        pub structure_units: Quantity<f64>,
    }

    /// 1U frame (6061 aluminum, anodized black).
    #[sysml::part]
    #[sysml::specializes(OresatFrame)]
    #[sysml::satisfy(req = CubeSatStructureReq, id = "OSAT-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Frame1U {
        /// Source: OreSat0 › Flight Heritage, we want it (line 57): "a 1U CubeSat that provides"
        #[sysml::attr(redefines = "structureUnits", dimensionless, default = 1.0)]
        pub structure_units: Quantity<f64>,
    }

    /// 2U frame.
    #[sysml::part]
    #[sysml::specializes(OresatFrame)]
    #[sysml::satisfy(req = CubeSatStructureReq, id = "OSAT-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct Frame2U {
        /// Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(redefines = "structureUnits", dimensionless, default = 2.0)]
        pub structure_units: Quantity<f64>,
    }

    /// Common class of the OreSat product line: each satellite states its own orbit altitude.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatSatellite {
        #[sysml::attr(unit = "m", tbd_value = "abstract class: each variant states its own orbit altitude")]
        pub orbit_altitude: Quantity<f64>,
    }

    /// OreSat0 (1U): flight-heritage satellite.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::satisfy(req = SolarModuleLimitReq, id = "OSAT-REQ-002")]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can, to = battery.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToEndCard", from = c3.can, to = end_card.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToStarTracker", from = c3.can, to = star_tracker.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAcs", from = c3.can, to = acs.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToGps", from = c3.can, to = gps.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWifi", from = c3.can, to = dxwifi.can)]
    #[sysml::connect(interface = RfLink, name = "c3UhfToEndCardAntenna", from = c3.uhf_radio, to = end_card.rf_in)]
    #[derive(Debug, Clone, Copy)]
    pub struct Oresat0 {
        /// Source: OreSat0 › Flight Heritage, we want it (line 57): "launched to a 525 km sun synchronous low earth orbit" (525 km converted to m)
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 525000.0)]
        pub orbit_altitude: Quantity<f64>,
        /// Source: 2024-08-01: Mission Update (line 185): "We're now down to 370 km" (370 km converted to m)
        #[sysml::attr(unit = "m", default = 370000.0)]
        pub decayed_orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: Frame1U,
        #[sysml::part]
        pub c3: C3Computer,
        #[sysml::part]
        pub battery: BatteryCard,
        /// Source: THANK YOU (line 126): "4x solar modules (v5.3)"
        #[sysml::part(mult = "4")]
        pub solar: [SolarModule; 4],
        #[sysml::part]
        pub end_card: EndCard,
        /// Source: THANK YOU (line 126): "+Z End Cap (v1.1)" and "-Z End Cap (v1.2)"
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub star_tracker: StarTrackerCard,
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part]
        pub gps: SdrGpsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
    }

    /// OreSat0.5 (2U): ADCS and CFC technology demonstration. The C3 and battery are the common
    /// OreSat bus cards; the sources do not itemize the 0.5 card list beyond ADCS and CFC.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can, to = battery.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAcs", from = c3.can, to = acs.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfcProcessor0", from = c3.can, to = cfc_processor[0].can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfcProcessor1", from = c3.can, to = cfc_processor[1].can)]
    #[derive(Debug, Clone, Copy)]
    pub struct Oresat05 {
        /// Source: Oregon's Second Satellite! (line 49): "it was deployed into a 510 km sun synchronous low earth orbit" (510 km converted to m)
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 510000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: Frame2U,
        #[sysml::part]
        pub c3: C3Computer,
        /// Source: 2024-12-23: Update (line 87): "We noticed that our batteries were very slowly discharging" (qualitative only; no value given)
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub acs: AcsCard,
        /// Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels" (OreSat bus ADCS; per-satellite fit inferred from the 0.5 ADCS demo)
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        /// Source: Attitude Control System (ACS) (line 189): "using our 3 magnetorquers"
        #[sysml::part(mult = "3")]
        pub magnetorquer: [Magnetorquer; 3],
        #[sysml::part]
        pub cfc_sensor: CfcSensor,
        /// Source: Cirrus Flux Cam mission (line 247): "These two card controls the CFC camera and cooler."
        #[sysml::part(mult = "2")]
        pub cfc_processor: [CfcProcessorCard; 2],
    }

    /// OreSat1 (2U, called 'OreSat' on its page): OreSat Live and CFC missions. The C3 and battery
    /// are the common OreSat bus cards; the orbit altitude is not stated for this satellite.
    #[sysml::part]
    #[sysml::specializes(OresatSatellite)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can, to = battery.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWifi", from = c3.can, to = dxwifi.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfcProcessor0", from = c3.can, to = cfc_processor[0].can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfcProcessor1", from = c3.can, to = cfc_processor[1].can)]
    #[derive(Debug, Clone, Copy)]
    pub struct Oresat1 {
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", tbd_value = "orbit altitude not stated for OreSat1 in the sources (the 400 km figure is a mission nickname)")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: Frame2U,
        #[sysml::part]
        pub c3: C3Computer,
        #[sysml::part]
        pub battery: BatteryCard,
        /// Source: Mission 1: OreSat Live (line 1): "DxWiFi is our long distance WiFi project."
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        /// Source: OreSat Live mission (line 211): "The helical or high gain antenna is the spiral, single-pronged antenna on the +Z face"
        #[sysml::part]
        pub helical_antenna: HelicalAntenna,
        #[sysml::part]
        pub live_camera: OreSatLiveCamera,
        #[sysml::part]
        pub cfc_sensor: CfcSensor,
        /// Source: Cirrus Flux Cam mission (line 247): "These two card controls the CFC camera and cooler."
        #[sysml::part(mult = "2")]
        pub cfc_processor: [CfcProcessorCard; 2],
    }
}
/// Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every OreSat satellite.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// Frame carried on the CAN bus between cards (over the backplane).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanFrame {
        #[sysml::attr(unit = "Hz", tbd_value = "CAN bit rate is not stated in any source page read so far")]
        pub bit_rate: Quantity<f64>,
    }

    /// RF signal carried between a C3 radio and an antenna.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "carrier frequency is stated per antenna, see TurnstileAntenna")]
        pub frequency: Quantity<f64>,
    }

    /// Directed CAN port (connect to `Conjugated<CanPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub frame: CanFrame,
    }

    /// Directed RF port (connect to `Conjugated<RfPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub signal: RfSignal,
    }

    /// CAN bus link between cards (modeled point to point; the bus itself is multi-drop).
    #[sysml::interface]
    pub struct CanBusLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }

    /// RF link between a C3 radio and an antenna.
    #[sysml::interface]
    pub struct RfLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
