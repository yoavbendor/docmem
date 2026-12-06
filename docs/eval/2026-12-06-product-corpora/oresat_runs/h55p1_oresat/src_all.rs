/// STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing and wiring
/// the subsystems. Finish here, then run `cargo test` + emit + `rsysdsl audit` + `rsysdsl lint`.
#[sysml::package(name = "OresatBusContext", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusSubsystems::*")]
pub mod context {
    use super::subsystems::*;
    use super::types::*;
    use super::*;

    /// OreSat product line: the three satellites built from the shared OreSat card bus.
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OresatBusSystem {
        #[sysml::part]
        pub oresat0: OreSat0Spacecraft,
        #[sysml::part]
        pub oresat05: OreSat05Spacecraft,
        #[sysml::part]
        pub oresat1: OreSat1Spacecraft,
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

    /// The OreSat structure shall comply with the CubeSat Developer's Specification (v13 and later).
    #[sysml::requirement(id = "OR-REQ-001")]
    #[sysml::rationale("Source: OreSat bus subsystems (line 67): \"v13 and later\" (structure is compliant to the CubeSat Developer's Specification)")]
    #[sysml::require_constraint(required_spec_version <= measured_spec_version)]
    #[derive(Debug, Clone, Copy)]
    pub struct StructureComplianceReq {
        /// Source: OreSat bus subsystems (line 67): "v13 and later"
        #[sysml::attr(dimensionless, default = 13.0)]
        pub required_spec_version: f64,
        #[sysml::attr(dimensionless, evidence)]
        pub measured_spec_version: f64,
    }
}
/// STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable subsystem blueprints (`part def`),
/// typed by layer-1 ports and satisfying layer-2 requirements. Run `cargo test` before STEP 4.
#[sysml::package(name = "OresatBusSubsystems", require_source)]
#[sysml::import("OresatBusTypes::*")]
#[sysml::import("OresatBusRequirements::*")]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod subsystems {
    use super::requirements::*;
    use super::types::*;
    use super::*;

    /// Shared 1U/2U/3U aluminum frame (card-cage structure).
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[sysml::satisfy(req = StructureComplianceReq, id = "OR-REQ-001")]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatFrame {}

    /// Solar module on one structure face (shared design, v5.3).
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct SolarModule {
        /// Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun."
        #[sysml::attr(unit = "W", default = 2.0)]
        pub full_sun_power: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "Each module has two 30% efficient GaAs solar cells"
        #[sysml::attr(dimensionless, default = 0.30)]
        pub cell_efficiency: f64,
    }

    /// Battery card (shared design, v3).
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct BatteryCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
        /// Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)"
        #[sysml::attr(unit = "V", default = 7.2)]
        pub nominal_voltage: Quantity<f64>,
        #[sysml::attr(unit = "J", tbd_value = "sources conflict: 37 Wh (OreSat bus subsystems, line 67) vs 38 Wh (THANK YOU, line 126)")]
        pub energy: Quantity<f64>,
    }

    /// C3 onboard computer card (shared design, v5).
    /// Provenance: OreSat bus subsystems (line 67)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct C3Card {
        #[sysml::port]
        pub can: CanPort,
        #[sysml::port]
        pub uhf_radio: RfPort,
    }

    /// Deployable tri-band turnstile antenna. The frequencies are stated for the OreSat0
    /// turnstile only (THANK YOU, line 99); no other satellite's antenna frequencies are stated.
    /// Provenance: THANK YOU (line 99)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct TurnstileAntenna {
        #[sysml::port]
        pub rf: Conjugated<RfPort>,
        /// Source: THANK YOU (line 99): "UHF @ 436.5 MHz"
        #[sysml::attr(unit = "Hz", default = 436.5e6)]
        pub uhf_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 99): "L band @ 1.265 GHz"
        #[sysml::attr(unit = "Hz", default = 1.265e9)]
        pub l_band_frequency: Quantity<f64>,
        /// Source: THANK YOU (line 99): "L1 band @ 1.575 GHz"
        #[sysml::attr(unit = "Hz", default = 1.575e9)]
        pub l1_frequency: Quantity<f64>,
    }

    /// End card carrying the deployable antenna (+Z).
    /// Provenance: THANK YOU (line 99)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCard {
        #[sysml::part]
        pub antenna: TurnstileAntenna,
    }

    /// Magnetometer (Memsic HMC3883A).
    /// Provenance: Attitude Determination System (ADS) (line 147)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetometer {}

    /// End cap board on the +Z or -Z face, with two magnetometers.
    /// Provenance: Attitude Determination System (ADS) (line 147)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct EndCap {
        /// Source: Attitude Determination System (ADS) (line 147): "2x Memsic HMC3883A magnetometers are on each End Cap"
        #[sysml::part(mult = "2")]
        pub magnetometer: [Magnetometer; 2],
    }

    /// Star tracker card (ON Semi AR0134 camera).
    /// Provenance: Attitude Determination System (ADS) (line 147)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct StarTrackerCard {}

    /// SDR GPS receiver card.
    /// Provenance: THANK YOU (line 99)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct GpsCard {}

    /// ACS card: 6 DOF IMU and magnetometer circuitry.
    /// Provenance: THANK YOU (line 126)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct AcsCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
        /// Source: THANK YOU (line 126): "6 DOF IMU and circuitry to communicate with magnetometers"
        #[sysml::attr(dimensionless, default = 6.0)]
        pub imu_dof: f64,
    }

    /// Reaction wheel with its custom motor driver board.
    /// Provenance: Attitude Control System (ACS) (line 189)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct ReactionWheel {
        #[sysml::attr(unit = "N*m", tbd_value = "wheel torque not stated in sources")]
        pub torque: Quantity<f64>,
    }

    /// Magnetorquer used to push against Earth's magnetic field.
    /// Provenance: Attitude Control System (ACS) (line 189)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct Magnetorquer {}

    /// DxWiFi long-distance WiFi experiment card (Octavo + Atheros AR9271 + S band PA).
    /// Provenance: THANK YOU (line 126)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct DxWiFiCard {
        #[sysml::attr(unit = "Hz", tbd_value = "S band carrier frequency not stated in sources")]
        pub carrier_frequency: Quantity<f64>,
    }

    /// CFC processor card: controls the CFC camera and cooler.
    /// Provenance: Cirrus Flux Cam mission (line 247)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcProcessorCard {
        #[sysml::port]
        pub can: Conjugated<CanPort>,
    }

    /// CFC sensor card: short wave infrared (SWIR) camera.
    /// Provenance: Cirrus Flux Cam mission (line 247)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct CfcSensorCard {}

    /// High-gain helical antenna on the +Z face.
    /// Provenance: OreSat Live mission (line 211)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct HelicalAntenna {
        #[sysml::port]
        pub rf: Conjugated<RfPort>,
    }

    /// OreSat Live camera and lens (mission 1 payload).
    /// Provenance: OreSat Live mission (line 211)
    #[sysml::part]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatLiveCamera {}

    /// Shared bus of every OreSat satellite: frame, C3, battery, end card and end caps.
    /// Provenance: The OreSat Bus (line 61)
    #[sysml::part(abstract)]
    #[sysml::connect(interface = CanBusLink, name = "c3ToBattery", from = c3.can, to = battery.can)]
    #[sysml::connect(interface = RfLink, name = "c3ToTurnstile", from = c3.uhf_radio, to = end_card.antenna.rf)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSatSpacecraft {
        #[sysml::attr(dimensionless, tbd_value = "size set per satellite by subclasses")]
        pub size_u: f64,
        #[sysml::attr(unit = "m", tbd_value = "orbit set per satellite by subclasses")]
        pub orbit_altitude: Quantity<f64>,
        #[sysml::part]
        pub frame: OreSatFrame,
        #[sysml::part]
        pub c3: C3Card,
        #[sysml::part]
        pub battery: BatteryCard,
        #[sysml::part]
        pub end_card: EndCard,
        #[sysml::part(mult = "2")]
        pub end_cap: [EndCap; 2],
    }

    /// OreSat0: 1U satellite.
    /// Provenance: OreSat0 (line 1)
    #[sysml::part]
    #[sysml::specializes(OreSatSpacecraft)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat0Spacecraft {
        /// Source: OreSat0 (line 1): "a 1U CubeSat that provides"
        #[sysml::attr(redefines = "sizeU", dimensionless, default = 1.0)]
        pub size_u: f64,
        /// Source: OreSat0 (line 1): "525 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 525000.0)]
        pub orbit_altitude: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "That's 4 boards for a 1U"
        #[sysml::part(mult = "4")]
        pub solar_module: [SolarModule; 4],
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part]
        pub star_tracker: StarTrackerCard,
        #[sysml::part]
        pub gps: GpsCard,
        #[sysml::part]
        pub dxwifi: DxWiFiCard,
    }

    /// OreSat0.5: 2U ADCS and CFC technology demonstrator.
    /// Provenance: OreSat0.5 (line 1)
    #[sysml::part]
    #[sysml::specializes(OreSatSpacecraft)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat05Spacecraft {
        /// Source: OreSat0.5 (line 1): "OreSat0.5 is a 2U CubeSat"
        #[sysml::attr(redefines = "sizeU", dimensionless, default = 2.0)]
        pub size_u: f64,
        /// Source: OreSat0.5 (line 1): "510 km sun synchronous low earth orbit"
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", default = 510000.0)]
        pub orbit_altitude: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "Each 1U face of the OreSat structure can have a single solar module." (2U = 2 modules per face on 4 faces = 8; derived from this rule)
        #[sysml::part(mult = "8")]
        pub solar_module: [SolarModule; 8],
        /// Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels to precisely control which way OreSat is pointed."
        #[sysml::part(mult = "4")]
        pub reaction_wheel: [ReactionWheel; 4],
        /// Source: Attitude Control System (ACS) (line 189): "using our 3 magnetorquers"
        #[sysml::part(mult = "3")]
        pub magnetorquer: [Magnetorquer; 3],
        #[sysml::part]
        pub acs: AcsCard,
        #[sysml::part]
        pub cfc_processor: CfcProcessorCard,
        #[sysml::part]
        pub cfc_sensor: CfcSensorCard,
    }

    /// OreSat1: 2U flagship satellite with two missions (OreSat Live and CFC).
    /// Provenance: OreSat (line 1)
    #[sysml::part]
    #[sysml::specializes(OreSatSpacecraft)]
    #[derive(Debug, Clone, Copy)]
    pub struct OreSat1Spacecraft {
        /// Source: OreSat (line 1): "OreSat is a 2U CubeSat"
        #[sysml::attr(redefines = "sizeU", dimensionless, default = 2.0)]
        pub size_u: f64,
        #[sysml::attr(redefines = "orbitAltitude", unit = "m", tbd_value = "OreSat1 orbit altitude not stated in sources")]
        pub orbit_altitude: Quantity<f64>,
        /// Source: OreSat bus subsystems (line 67): "Each 1U face of the OreSat structure can have a single solar module." (2U = 2 modules per face on 4 faces = 8; derived from this rule)
        #[sysml::part(mult = "8")]
        pub solar_module: [SolarModule; 8],
        #[sysml::part]
        pub helical_antenna: HelicalAntenna,
        #[sysml::part]
        pub live_camera: OreSatLiveCamera,
        #[sysml::part]
        pub cfc_processor: CfcProcessorCard,
        #[sysml::part]
        pub cfc_sensor: CfcSensorCard,
    }
}
/// STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
/// Edit THIS module first, then run `cargo test` before moving to STEP 2.
#[sysml::package(name = "OresatBusTypes", require_source)]
#[sysml::import("ScalarValues::*")]
#[sysml::import("SI::*")]
pub mod types {
    use super::*;

    /// One CAN bus message between OreSat cards.
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanMessage {
        #[sysml::attr(unit = "s", tbd_value = "CAN message period not stated in any passage read")]
        pub period: Quantity<f64>,
    }

    /// One radio link signal (UHF downlink, L band, GPS L1, S band).
    #[sysml::item]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfSignal {
        #[sysml::attr(unit = "Hz", tbd_value = "generic signal: each link's carrier is set on its antenna or card, not here")]
        pub carrier: Quantity<f64>,
    }

    /// CAN bus port (directed output; cards receive through Conjugated<CanPort>).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct CanPort {
        #[sysml::out_item]
        pub message: CanMessage,
    }

    /// Radio port (directed output; antennas receive through Conjugated<RfPort>).
    #[sysml::port]
    #[derive(Debug, Clone, Copy, Default)]
    pub struct RfPort {
        #[sysml::out_item]
        pub signal: RfSignal,
    }

    /// CAN bus link between two cards.
    #[sysml::interface]
    pub struct CanBusLink {
        #[sysml::end]
        pub source: CanPort,
        #[sysml::end]
        pub sink: Conjugated<CanPort>,
    }

    /// Radio link from the C3 transceiver to an antenna.
    #[sysml::interface]
    pub struct RfLink {
        #[sysml::end]
        pub source: RfPort,
        #[sysml::end]
        pub sink: Conjugated<RfPort>,
    }
}
