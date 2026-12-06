/// Layer 4 (`OresatBusContext`): the single top-level context, the OreSat product line.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// Top-level OreSat product line built from one modular card bus: OreSat0 (1U), OreSat0.5 (2U), OreSat1 (2U).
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
/// Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat bus sources.
#[sysml::package(name = "OresatBusRequirements", require_source)]
#[sysml::import("ModelingMetadata::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod requirements {
    use super::*;

    /// OreSat structure must comply with the CubeSat Developer's Specification revision 13 or later.
    #[sysml::requirement(id = "OB-REQ-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"OreSat structure is compliant to the [CubeSat Developer's Specification](https://www.cubesat.org/cubesatinfo) v13 and later.\"")]
    #[sysml::require_constraint(measured_spec_revision >= min_spec_revision)]
    #[derive(Debug, Clone, Copy)]
    pub struct CubeSatComplianceReq {
        /// Source: OreSat bus subsystems (line 67): "v13 and later"
        #[sysml::attr(dimensionless, default = 13.0)]
        pub min_spec_revision: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_spec_revision: f64,
    }

    /// Each 1U face of the structure can carry at most a single solar module.
    #[sysml::requirement(id = "OB-REQ-002")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"Each 1U face of the OreSat structure can have a single solar module.\"")]
    #[sysml::require_constraint(modules_per_face <= max_modules_per_face)]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModuleFaceLimitReq {
        /// Source: OreSat bus subsystems (line 67): "Each 1U face of the OreSat structure can have a single solar module."
        #[sysml::attr(dimensionless, default = 1.0)]
        pub max_modules_per_face: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub modules_per_face: f64,
    }
}
/// Layer 3 (`OresatBusSubsystems`): card and module part definitions, each defined once and reused,
/// plus the three satellites that compose them (OreSat0, OreSat0.5, OreSat1).
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Structure frame (anodized aluminium frames bolted together). Provenance: OreSat bus subsystems.
    #[sysml::part]
    #[sysml::satisfy(req = CubeSatComplianceReq, id = "OB-REQ-001")]
    #[sysml::satisfy(req = SolarModuleFaceLimitReq, id = "OB-REQ-002")]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatFrame {}

    /// C3 onboard computer card (UHF transceiver, L band receiver). Provenance: OreSat bus subsystems.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Card {
        #[sysml::port]
        pub can: CanPort,
        #[sysml::port]
        pub rf_uhf: RfPort,
    }

    /// Battery card (two battery packs). Provenance: OreSat bus subsystems.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        /// Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(unit = "V", default = 7.2)]
        pub nominal_voltage: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "5.2 Ah = 37 Wh" (37 Wh = 133200 J; the OreSat0 page gives 38 Wh)
        #[sysml::attr(unit = "J", default = 133200.0)]
        pub energy_capacity: Quantity<f64>,
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Solar module card (one per 1U face). Provenance: OreSat bus subsystems.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 67): "two 30% efficient GaAs solar cells"
        #[sysml::attr(dimensionless, default = 0.30)]
        pub cell_efficiency: f64,
        /// Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun."
        #[sysml::attr(unit = "W", default = 2.0)]
        pub full_sun_power: Quantity<f64>,
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Star tracker card (camera for star pattern attitude). Provenance: Attitude Determination System (ADS).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTrackerCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// SDR GPS card. Provenance: Attitude Determination System (ADS).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct GpsCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// ACS card (IMU and magnetometer interface). Provenance: Attitude Control System (ACS).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AdcsCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// Reaction wheel card (one per wheel). Provenance: Attitude Control System (ACS).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// DxWiFi long-distance WiFi card. Provenance: OreSat Live mission.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DxWifiCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
        #[sysml::port]
        pub rf: RfPort,
    }

    /// CFC processor card, which hosts the CFC sensor. Provenance: Cirrus Flux Cam mission.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcProcessorCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
        #[sysml::part]
        pub cfc_sensor: CfcSensor,
    }

    /// CFC short wave infrared sensor (child of the CFC processor). Provenance: Cirrus Flux Cam mission.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcSensor {}

    /// Diode test card (OreSat0.5 only, per its cards.csv). Provenance: OreSat0.5 cards.csv.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DiodeTestCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// +Z end card with deployable tri-band turnstile antenna. Provenance: OreSat bus subsystems.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCard {
        /// Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 436500000.0)]
        pub uhf_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "L band @ 1.265 GHz"
        #[sysml::attr(unit = "Hz", default = 1265000000.0)]
        pub l_band_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 126): "L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 1575000000.0)]
        pub l1_frequency: Quantity<f64>,
        #[sysml::port]
        pub rf: Conjugated<RfPort>,
    }

    /// Magnetometer (HMC3883A). Provenance: Attitude Determination System (ADS).
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// End cap with two magnetometers. Provenance: OreSat0 page, Card 1 and End Cap list.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        #[sysml::part(mult = "2")]
        pub magnetometer: [Magnetometer; 2],
    }

    /// Helical high gain antenna for OreSat1 video downlink. Provenance: OreSat Live mission.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct HelicalAntenna {
        #[sysml::port]
        pub rf: Conjugated<RfPort>,
    }

    /// Common OreSat satellite class. Form factor and orbit differ per satellite, so they are TBD here
    /// and redefined on each satellite (OreSat0, OreSat05, OreSat1).
    #[sysml::part(abstract)]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatBusSatellite {
        #[sysml::attr(dimensionless, tbd_value = "varies per satellite: redefined on each satellite")]
        pub form_factor_u: f64,
        #[sysml::attr(unit = "m", tbd_value = "varies per satellite: redefined on each satellite")]
        pub orbit_altitude: Quantity<f64>,
    }

    /// OreSat0 (1U): flight heritage satellite. Provenance: OreSat0 page.
    #[sysml::part]
    #[sysml::specializes(OresatBusSatellite)]
    #[sysml::connect(interface = CanLink, name = "c3ToBattery1", from = c3.can, to = battery_1.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToStarTracker1", from = c3.can, to = star_tracker_1.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToGps", from = c3.can, to = gps.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToAdcs", from = c3.can, to = adcs.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToDxWifi", from = c3.can, to = dxwifi.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar1", from = c3.can, to = solar[0].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar2", from = c3.can, to = solar[1].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar3", from = c3.can, to = solar[2].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar4", from = c3.can, to = solar[3].can)]
    #[sysml::connect(interface = RfLink, name = "uhfC3ToEndCard", from = c3.rf_uhf, to = end_card.rf)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0 {
        /// Source: OreSat0 › Flight Heritage, we want it (line 57): "a 1U CubeSat that provides"
        #[sysml::attr(redefines = "formFactorU", dimensionless, default = 1.0)]
        pub form_factor_u: f64,
        /// Source: OreSat0 › Flight Heritage, we want it (line 57): "It was launched to a 525 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 525000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: OresatFrame,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub battery_1: BatteryCard,
        #[sysml::part(mult = "4")]
        pub solar: [SolarModule; 4],
        #[sysml::part]
        pub star_tracker_1: StarTrackerCard,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
    }

    /// OreSat0.5 (2U): technology demonstration of ADCS and CFC. Provenance: OreSat0.5 page.
    #[sysml::part]
    #[sysml::specializes(OresatBusSatellite)]
    #[sysml::connect(interface = CanLink, name = "c3ToBattery1", from = c3.can, to = battery_1.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToStarTracker1", from = c3.can, to = star_tracker_1.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToGps", from = c3.can, to = gps.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToAdcs", from = c3.can, to = adcs.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToDxWifi", from = c3.can, to = dxwifi.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar1", from = c3.can, to = solar[0].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar2", from = c3.can, to = solar[1].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar3", from = c3.can, to = solar[2].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar4", from = c3.can, to = solar[3].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar5", from = c3.can, to = solar[4].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar6", from = c3.can, to = solar[5].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw1", from = c3.can, to = reaction_wheel[0].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw2", from = c3.can, to = reaction_wheel[1].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw3", from = c3.can, to = reaction_wheel[2].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw4", from = c3.can, to = reaction_wheel[3].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToCfcProcessor", from = c3.can, to = cfc_processor.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToDiodeTest", from = c3.can, to = diode_test.can)]
    #[sysml::connect(interface = RfLink, name = "uhfC3ToEndCard", from = c3.rf_uhf, to = end_card.rf)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05 {
        /// Source: OreSat0.5 (line 1): "OreSat0.5 is a 2U CubeSat that is a technology demonstration"
        #[sysml::attr(redefines = "formFactorU", dimensionless, default = 2.0)]
        pub form_factor_u: f64,
        /// Source: OreSat0.5 (line 1): "deployed into a 510 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 510000.0)]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: OresatFrame,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub battery_1: BatteryCard,
        #[sysml::part(mult = "6")]
        pub solar: [SolarModule; 6],
        #[sysml::part]
        pub star_tracker_1: StarTrackerCard,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        #[sysml::part]
        pub cfc_processor: CfcProcessorCard,
        #[sysml::part]
        pub diode_test: DiodeTestCard,
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
    }

    /// OreSat1 (2U): Cirrus Flux Camera and OreSat Live mission. Provenance: OreSat1 page.
    #[sysml::part]
    #[sysml::specializes(OresatBusSatellite)]
    #[sysml::connect(interface = CanLink, name = "c3ToBattery1", from = c3.can, to = battery_1.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToStarTracker1", from = c3.can, to = star_tracker_1.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToGps", from = c3.can, to = gps.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToAdcs", from = c3.can, to = adcs.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToDxWifi", from = c3.can, to = dxwifi.can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar1", from = c3.can, to = solar[0].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar2", from = c3.can, to = solar[1].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar3", from = c3.can, to = solar[2].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar4", from = c3.can, to = solar[3].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar5", from = c3.can, to = solar[4].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToSolar6", from = c3.can, to = solar[5].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw1", from = c3.can, to = reaction_wheel[0].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw2", from = c3.can, to = reaction_wheel[1].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw3", from = c3.can, to = reaction_wheel[2].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToRw4", from = c3.can, to = reaction_wheel[3].can)]
    #[sysml::connect(interface = CanLink, name = "c3ToCfcProcessor", from = c3.can, to = cfc_processor.can)]
    #[sysml::connect(interface = RfLink, name = "uhfC3ToEndCard", from = c3.rf_uhf, to = end_card.rf)]
    #[sysml::connect(interface = RfLink, name = "dxwifiToHelical", from = dxwifi.rf, to = helical_antenna.rf)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1 {
        /// Source: OreSat (line 1): "OreSat is a 2U CubeSat that will be deployed into low earth orbit"
        #[sysml::attr(redefines = "formFactorU", dimensionless, default = 2.0)]
        pub form_factor_u: f64,
        /// TBD: no orbit altitude for OreSat1 in the sources ("400 km" appears only in the mission tagline).
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", tbd_value = "OreSat1 orbit altitude not stated in the sources")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: OresatFrame,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub battery_1: BatteryCard,
        #[sysml::part(mult = "6")]
        pub solar: [SolarModule; 6],
        #[sysml::part]
        pub star_tracker_1: StarTrackerCard,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub adcs: AdcsCard,
        #[sysml::part]
        pub dxwifi: DxWifiCard,
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        #[sysml::part]
        pub cfc_processor: CfcProcessorCard,
        #[sysml::part]
        pub helical_antenna: HelicalAntenna,
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
    }
}
/// Layer 1 (`OresatBusTypes`): ports and interfaces of the OreSat card-cage bus.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// CAN frame carried between the C3 and the other cards on the card-cage bus.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanFrame {
        #[sysml::attr(unit = "Hz", tbd_value = "CAN bit rate is not stated in any source")]
        pub bit_rate: Quantity<f64>,
    }

    /// RF signal carried through the backplane between radios and antennas.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "carrier is set per link, see EndCard")]
        pub carrier: Quantity<f64>,
    }

    /// CAN node port (directed; cards receive through Conjugated<CanPort>).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub frame: CanFrame,
    }

    /// RF port (directed; antennas receive through Conjugated<RfPort>).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub signal: RfSignal,
    }

    /// CAN link between the C3 and a card node.
    #[sysml::interface]
    pub struct CanLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }

    /// RF link through the backplane to an antenna.
    #[sysml::interface]
    pub struct RfLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
