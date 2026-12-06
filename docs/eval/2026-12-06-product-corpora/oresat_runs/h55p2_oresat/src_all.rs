/// STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing the three satellites.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::requirements::*;
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level OreSat card-bus product line: OreSat0, OreSat0.5 and OreSat1 built from the shared bus cards.
    #[sysml::part]
    #[sysml::satisfy(req = BusScalabilityReq, id = "OB-REQ-001")]
    #[sysml::satisfy(req = SpecComplianceReq, id = "OB-REQ-002")]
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
#[sysml::package(name = "OresatBusRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// OreSat structure can be scaled from 1U to 3U.
    #[sysml::requirement(id = "OB-REQ-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"can be scaled from 1U to 3U\"")]
    #[sysml::require_constraint(size_u <= max_size_u)]
    #[derive(Debug, Clone, Copy)]
    pub struct BusScalabilityReq {
        /// Source: OreSat bus subsystems (line 67): "can be scaled from 1U to 3U"
        #[sysml::attr(dimensionless, default = 3.0)]
        pub max_size_u: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub size_u: Quantity<f64>,
    }

    /// OreSat structure is compliant to the CubeSat Developer's Specification v13 and later.
    #[sysml::requirement(id = "OB-REQ-002")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"v13 and later\"")]
    #[sysml::require_constraint(min_spec_version <= spec_version)]
    #[derive(Debug, Clone, Copy)]
    pub struct SpecComplianceReq {
        /// Source: OreSat bus subsystems (line 67): "v13 and later"
        #[sysml::attr(dimensionless, default = 13.0)]
        pub min_spec_version: Quantity<f64>,
        #[sysml::attr(dimensionless, evidence)]
        pub spec_version: Quantity<f64>,
    }
}
/// STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable card and module definitions plus the three satellites.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// C3 onboard computer card (CAN master, UHF radio). Provenance: OreSat bus subsystems (line 67).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Card {
        #[sysml::port]
        pub can: CanPort,
        #[sysml::port]
        pub rf: RfPort,
    }

    /// Battery card with two independent battery packs.
    /// Provenance: OreSat bus subsystems (line 67). THANK YOU (line 126) lists 38 Wh (2x 2.6 Ah); the bus page gives 37 Wh; 37 Wh is used.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(unit = "V", default = 7.2)]
        pub nominal_voltage: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "5.2 Ah = 37 Wh" (37 Wh x 3600 s/h = 133200 J)
        #[sysml::attr(unit = "J", default = 133200.0)]
        pub energy: Quantity<f64>,
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Solar module mounted on one 1U face of the structure. Provenance: OreSat bus subsystems (line 67).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun"
        #[sysml::attr(unit = "W", default = 2.0)]
        pub full_sun_power: Quantity<f64>,
    }

    /// Deployable tri-band turnstile antenna on the +Z end card. Provenance: THANK YOU (line 126).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TurnstileAntenna {
        /// Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 436500000.0)]
        pub uhf_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 1265000000.0)]
        pub l_band_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 1575000000.0)]
        pub l1_frequency: Quantity<f64>,
    }

    /// End card (top or bottom card slot) that holds the deployable antenna. Provenance: THANK YOU (line 126).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
        #[sysml::port]
        pub rf: Conjugated<RfPort>,
        #[sysml::part]
        pub antenna: TurnstileAntenna,
    }

    /// Magnetometer on an end cap (Memsic HMC3883A). Provenance: THANK YOU (line 126).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// End cap board on the +Z or -Z face, carrying two magnetometers. Provenance: OreSat bus subsystems (line 67).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        #[sysml::part(mult = "2")]
        pub magnetometer: [Magnetometer; 2],
    }

    /// Star tracker card (ON Semi AR0134 camera). Provenance: OreSat bus subsystems (line 119).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTrackerCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// SDR GPS receiver card (Maxim MAX2771). Provenance: OreSat bus subsystems (line 119).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct GpsCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// ACS card with IMU and magnetometer read-out. Provenance: THANK YOU (line 126).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AcsCard {
        /// Source: THANK YOU (line 126): "6 DOF IMU"
        #[sysml::attr(dimensionless, default = 6.0)]
        pub imu_dof: Quantity<f64>,
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Reaction wheel for attitude control. Count of 4 is a multiplicity on the ADCS usage.
    /// Provenance: OreSat bus subsystems (line 119): "We use 4 reaction wheels".
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {}

    /// Magnetorquer for attitude control. Count of 3 is a multiplicity on the ADCS usage.
    /// Provenance: OreSat bus subsystems (line 119): "using our 3 magnetorquers".
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetorquer {}

    /// DxWiFi long-distance WiFi card. Provenance: OreSat Live mission (line 211).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DxWiFiCard {
        /// Source: Mission 1: OreSat live (Oregon's very own 400 km long selfie stick) › We coordinate a place and time (line 61): "Our record so far: 125 km"
        #[sysml::attr(unit = "m", default = 125000.0)]
        pub record_range: Quantity<f64>,
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Cirrus Flux Camera control card (camera and cooler). Count of 2 is a multiplicity.
    /// Provenance: Cirrus Flux Cam mission (line 247): "These two card controls the CFC camera and cooler."
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Short wave infrared camera of the CFC payload. Provenance: Mission 2: CFC (line 1).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SwirCamera {}

    /// High-resolution USB camera with lens for the OreSat Live mission. Provenance: OreSat Live mission (line 211).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatLiveCamera {}

    /// Helical high-gain antenna on the +Z face. Provenance: OreSat Live mission (line 211).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct HelicalAntenna {}

    /// Abstract OreSat satellite: shared size and orbit attributes, redefined per satellite.
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatSatellite {
        #[sysml::attr(dimensionless, tbd_value = "size in U varies per satellite; set on each satellite")]
        pub size_u: Quantity<f64>,
        #[sysml::attr(unit = "m", tbd_value = "orbit altitude varies per satellite; set on each satellite")]
        pub orbit_altitude: Quantity<f64>,
    }

    /// OreSat0 (1U): C3, battery, +Z end card, star tracker, GPS, ACS and DxWiFi cards.
    /// Provenance: THANK YOU (line 126) (system list of OreSat0).
    #[sysml::part]
    #[sysml::specializes(OreSatSatellite)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can, to = battery_card.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToEndCard", from = c3.can, to = end_card.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToStarTracker", from = c3.can, to = star_tracker.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToGps", from = c3.can, to = gps.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToAcs", from = c3.can, to = acs.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWiFi", from = c3.can, to = dx_wifi.can)]
    #[sysml::connect(interface = RfLink, name = "c3ToEndCardRf", from = c3.rf, to = end_card.rf)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0 {
        /// Source: OreSat0 (line 1): "a 1U CubeSat that provides"
        #[sysml::attr(redefines = "sizeU", dimensionless, default = 1.0)]
        pub size_u: Quantity<f64>,
        /// Deployment altitude. Later status, 2024-08-01: Mission Update (line 185): "We're now down to 370 km" (orbit decaying from 525 km).
        /// Source: OreSat0 › Flight Heritage, we want it (line 57): "It was launched to a 525 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 525000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub battery_card: BatteryCard,
        /// Four solar modules, one per 1U face: "That's 4 boards for a 1U" (OreSat bus subsystems, line 67).
        #[sysml::part(mult = "4")]
        pub solar_module: [SolarModule; 4],
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub star_tracker: StarTrackerCard,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part]
        pub dx_wifi: DxWiFiCard,
    }

    /// OreSat0.5 (2U): battery, solar, ADCS (reaction wheels, magnetorquers) and CFC demonstration.
    /// Provenance: Oregon's Second Satellite! (line 49). Its C3 and GPS are not stated, so they are not modelled.
    #[sysml::part]
    #[sysml::specializes(OreSatSatellite)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05 {
        /// Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(redefines = "sizeU", dimensionless, default = 2.0)]
        pub size_u: Quantity<f64>,
        /// Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 510000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub battery_card: BatteryCard,
        /// Eight solar modules: two 1U-face rows of four, from the rule "Each 1U face ... can have a single solar module" (OreSat bus subsystems, line 67).
        #[sysml::part(mult = "8")]
        pub solar_module: [SolarModule; 8],
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        #[sysml::part(mult = "3")]
        pub magnetorquer: [Magnetorquer; 3],
        #[sysml::part(mult = "2")]
        pub cfc_card: [CfcCard; 2],
        #[sysml::part]
        pub swir_camera: SwirCamera,
    }

    /// OreSat1 (2U): C3, battery, +Z end card with helical antenna, DxWiFi, OreSat Live camera and CFC payload.
    /// Provenance: OreSat bus subsystems (line 67); OreSat Live mission (line 211); Mission 2: CFC (line 1).
    #[sysml::part]
    #[sysml::specializes(OreSatSatellite)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can, to = battery_card.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToEndCard", from = c3.can, to = end_card.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToDxWiFi", from = c3.can, to = dx_wifi.can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfc0", from = c3.can, to = cfc_card[0].can)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToCfc1", from = c3.can, to = cfc_card[1].can)]
    #[sysml::connect(interface = RfLink, name = "c3ToEndCardRf", from = c3.rf, to = end_card.rf)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1 {
        /// Source: Bringing Space to oregon (line 49): "OreSat is a 2U CubeSat"
        #[sysml::attr(redefines = "sizeU", dimensionless, default = 2.0)]
        pub size_u: Quantity<f64>,
        /// Orbit altitude is not stated for OreSat1: its page gives only LEO deployment from the ISS.
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", tbd_value = "OreSat1 orbit altitude not stated in any source (LEO from the ISS only)")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub battery_card: BatteryCard,
        /// Eight solar modules: two 1U-face rows of four, from the rule "Each 1U face ... can have a single solar module" (OreSat bus subsystems, line 67).
        #[sysml::part(mult = "8")]
        pub solar_module: [SolarModule; 8],
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
        #[sysml::part]
        pub helical_antenna: HelicalAntenna,
        #[sysml::part]
        pub dx_wifi: DxWiFiCard,
        #[sysml::part]
        pub live_camera: OreSatLiveCamera,
        #[sysml::part(mult = "2")]
        pub cfc_card: [CfcCard; 2],
        #[sysml::part]
        pub swir_camera: SwirCamera,
    }
}
/// STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// CAN bus frame exchanged between cards on the OreSat backplane.
    /// Sources say cards talk over CAN but give no bit rate, so it stays TBD.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanFrame {
        #[sysml::attr(unit = "Hz", tbd_value = "CAN bit rate not stated in any source")]
        pub bit_rate: Quantity<f64>,
    }

    /// Radio signal exchanged between the C3 radio and the end-card antenna.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "carrier is per antenna; no single carrier stated for the C3 link")]
        pub carrier: Quantity<f64>,
    }

    /// CAN bus port (directed output; receivers use `Conjugated<CanPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub frame: CanFrame,
    }

    /// Radio port (directed output; receivers use `Conjugated<RfPort>`).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub signal: RfSignal,
    }

    /// Typed interface carrying CAN frames between cards.
    #[sysml::interface]
    pub struct CanBusLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }

    /// Typed interface carrying radio signals.
    #[sysml::interface]
    pub struct RfLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
