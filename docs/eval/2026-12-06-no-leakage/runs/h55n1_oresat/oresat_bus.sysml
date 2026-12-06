package OresatBusTypes {
    doc /*
        STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
        Edit THIS module first, then run `cargo test` before moving to STEP 2.
    */
    private import ScalarValues::*;
    private import SI::*;

    abstract interface def OresatBusChannel {
        doc /* Abstract parent of every OreSat bus link (CAN backplane and radio links). */
    }

    item def CanFrame {
        doc /* CAN frame exchanged between cards over the backplane CAN bus. */
        attribute 'frame' : Real {
            @TbdMetadata::TBD {
                category = "unit";
                reason = "frame format not stated in source";
                resolveBy = "detailed";
            }
            @TbdMetadata::TBD {
                category = "value";
                reason = "skeleton: CAN frame content";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* Radio signal carried on an RF link (UHF downlink or L band). */
        attribute signal : Real {
            @TbdMetadata::TBD {
                category = "unit";
                reason = "modulation not stated in source";
                resolveBy = "detailed";
            }
            @TbdMetadata::TBD {
                category = "value";
                reason = "skeleton: RF signal content";
                resolveBy = "detailed";
            }
        }
    }

    port def CanPort {
        doc /* CAN bus port of a card (out direction on the controller, conjugated on the cards). */
        out item 'frame' : CanFrame;
    }

    port def RfPort {
        doc /* RF port of a radio (transmit side is out, receive side is conjugated). */
        out item signal : RfSignal;
    }

    interface def CanBusLink :> OresatBusChannel {
        doc /* CAN link between the C3 computer and a card. */
        end source : CanPort;
        end sink : ~CanPort;
    }

    interface def UhfDownlinkLink :> OresatBusChannel {
        doc /* UHF downlink from the C3 radio to a turnstile antenna. */
        end source : RfPort;
        end sink : ~RfPort;
    }
}

package OresatBusRequirements {
    doc /*
        STEP 2 of 4 — Layer 2 (`OresatBusRequirements`): requirements with explicit document provenance.
        Edit THIS module second, then run `cargo test` before moving to STEP 3.
    */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'REQ-OBUS-001'> FrameStandardReq {
        doc /* The OreSat structure is compliant to the CubeSat Developer's Specification v13 and later. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): 'OreSat structure is compliant to the CubeSat Developer's Specification v13 and later.'";
        }
        attribute minSpecRevision : Real default 13.0 {
            doc /* Source: OreSat bus subsystems (line 67): "v13 and later" */
        }
        attribute specRevision : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { minSpecRevision <= specRevision }
    }

    requirement def <'REQ-OBUS-002'> FrameScalingReq {
        doc /* The bus structure can be scaled from 1U to 3U. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): 'can be scaled from 1U to 3U'";
        }
        attribute maxFrameUnits : Real default 3.0 {
            doc /* Source: OreSat bus subsystems (line 67): "can be scaled from 1U to 3U" */
        }
        attribute frameUnits : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { frameUnits <= maxFrameUnits }
    }
}

package OresatBusSubsystems {
    doc /*
        STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable subsystem blueprints (`part def`),
        typed by layer-1 ports. Run `cargo test` before STEP 4.
    */
    private import ScalarValues::*;
    private import OresatBusTypes::*;
    private import SI::*;

    abstract part def OresatFrame {
        doc /* Shared bus frame: four anodized aluminum frames bolted together (1U to 3U scalable). */
        attribute frameUnits : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "frame size in U is set per satellite (1U or 2U)";
                resolveBy = "detailed";
            }
        }
    }

    part def OresatFrame1U :> OresatFrame {
        doc /* 1U frame (OreSat0). */
        attribute :>> frameUnits default 1.0 {
            doc /* Source: OreSat0 › Flight Heritage, we want it (line 57): "a 1U CubeSat" */
        }
    }

    part def OresatFrame2U :> OresatFrame {
        doc /* 2U frame (OreSat0.5 and OreSat1). */
        attribute :>> frameUnits default 2.0 {
            doc /* Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat" */
        }
    }

    part def SolarModule {
        doc /* Solar module on one structure face (two GaAs cells, MPPT, telemetry). */
        attribute efficiency : Real default 0.30 {
            doc /* Source: OreSat bus subsystems (line 67): "Each module has two 30% efficient GaAs solar cells" */
        }
        attribute powerFullSun : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun." */
        }
    }

    part def BatteryCard {
        doc /* Battery card with two independent 2S1P 18650 packs, fuel gauging and battery disconnect. */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute capacity : Real default 133200.0 [J] {
            doc /* Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh" (37 Wh = 133200 J) */
        }
        port can : ~CanPort;
    }

    part def C3Computer {
        doc /* C3 onboard computer: Cortex-M4 class MCU, UHF transceiver, L band receiver, power domain controller. */
        port can : CanPort;
        port uhfTx : RfPort;
        port lbandRx : ~RfPort;
    }

    part def TurnstileAntenna {
        doc /* Deployable tri-band turnstile antenna (UHF, L band, L1 band). */
        attribute uhfFrequency : Real default 436500000.0 [Hz] {
            doc /* Source: THANK YOU (line 99): "UHF @ 436.5 MHz" (436.5 MHz = 436500000 Hz) */
        }
        attribute lBandFrequency : Real default 1265000000.0 [Hz] {
            doc /* Source: THANK YOU (line 99): "L band @ 1.265 GHz" (1.265 GHz = 1265000000 Hz) */
        }
        attribute l1Frequency : Real default 1575000000.0 [Hz] {
            doc /* Source: THANK YOU (line 99): "L1 band @ 1.575 GHz" (1.575 GHz = 1575000000 Hz) */
        }
    }

    part def EndCard {
        doc /* End card (top or bottom card slot): holds the deployable antenna, joins solar modules and end caps. */
        part turnstile : TurnstileAntenna;
        port can : ~CanPort;
        port antennaRf : ~RfPort;
    }

    part def Magnetometer {
        doc /* HMC3883A magnetometer. */
    }

    part def EndCap {
        doc /* +Z or -Z end cap board carrying two magnetometers. */
        part magnetometer[2] : Magnetometer;
    }

    part def StarTracker {
        doc /* Star tracker card: ON Semi AR0134 camera, openstartracker software. */
        port can : ~CanPort;
    }

    part def AcsCard {
        doc /* Attitude control (ACS) card: IMU and magnetometer readout. */
        port can : ~CanPort;
    }

    part def ReactionWheel {
        doc /* Reaction wheel with its custom motor driver board. */
    }

    part def Magnetorquer {
        doc /* Magnetorquer coil used to push against the Earth's magnetic field. */
    }

    part def GpsReceiver {
        doc /* SDR GPS receiver card (Maxim MAX2771 raw IQ collection). */
        port can : ~CanPort;
    }

    part def DxWifiCard {
        doc /* DxWiFi long-distance WiFi card (Atheros AR9271 with Qorvo power amplifier). */
        port can : ~CanPort;
    }

    part def CfcControlCard {
        doc /* Cirrus Flux Camera control card (camera and cooler); the CFC flies two of them. */
        port can : ~CanPort;
    }

    part def SwirCamera {
        doc /* Short wave infrared camera of the Cirrus Flux Camera. */
    }

    part def OreSatLiveCamera {
        doc /* OreSat Live camera with Schmidt-Cassegrain lens (first prototypes). */
    }

    part def HelicalAntenna {
        doc /* Helical high-gain antenna on the +Z face (narrow beam, high data rate video). */
    }

    abstract part def OresatSatellite {
        doc /* Shared OreSat satellite class: each satellite is a variant that redefines the orbit altitude. */
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "orbit altitude is set per satellite; not stated for OreSat1 in sources";
                resolveBy = "detailed";
            }
        }
    }

    part def OreSat0 :> OresatSatellite {
        doc /* OreSat0 (1U): solar, battery, C3, end cards, end caps, star tracker, ACS, GPS and DxWiFi cards. */
        attribute :>> orbitAltitude default 525000.0 [m] {
            doc /* Source: OreSat0 › Flight Heritage, we want it (line 57): "525 km sun synchronous low earth orbit" */
        }
        part 'frame' : OresatFrame1U;
        part solarModule[4] : SolarModule;
        part battery : BatteryCard;
        part c3 : C3Computer;
        part endCard : EndCard;
        part endCap[2] : EndCap;
        part starTracker : StarTracker;
        part acs : AcsCard;
        part gps : GpsReceiver;
        part dxwifi : DxWifiCard;
        interface c3ToBattery : CanBusLink connect c3.can to battery.can;
        interface c3ToAcs : CanBusLink connect c3.can to acs.can;
        interface c3ToStarTracker : CanBusLink connect c3.can to starTracker.can;
        interface c3ToGps : CanBusLink connect c3.can to gps.can;
        interface c3ToDxWifi : CanBusLink connect c3.can to dxwifi.can;
        interface c3ToEndCard : CanBusLink connect c3.can to endCard.can;
        interface c3UhfToEndCardAntenna : UhfDownlinkLink connect c3.uhfTx to endCard.antennaRf;
    }

    part def OreSat05 :> OresatSatellite {
        doc /* OreSat0.5 (2U): ADCS technology demonstration and the CFC SWIR sensor. */
        attribute :>> orbitAltitude default 510000.0 [m] {
            doc /* Source: Oregon's Second Satellite! (line 49): "510 km sun synchronous low earth orbit" */
        }
        part 'frame' : OresatFrame2U;
        part acs : AcsCard;
        part reactionWheel[4] : ReactionWheel;
        part magnetorquer[3] : Magnetorquer;
        part cfcControl[2] : CfcControlCard;
        part swirCamera : SwirCamera;
    }

    part def OreSat1 :> OresatSatellite {
        doc /* OreSat1 (2U): C3 computer, Mission 1 OreSat Live (DxWiFi, helical antenna, camera) and Mission 2 CFC. */
        part 'frame' : OresatFrame2U;
        part c3 : C3Computer;
        part dxwifi : DxWifiCard;
        part helicalAntenna : HelicalAntenna;
        part liveCamera : OreSatLiveCamera;
        part cfcControl[2] : CfcControlCard;
        part swirCamera : SwirCamera;
        interface c3ToDxWifi : CanBusLink connect c3.can to dxwifi.can;
    }
}

package OresatBusContext {
    doc /*
        STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing the three satellites.
        Finish here, then run `cargo test` + emit + `rsysdsl audit` + `rsysdsl lint`.
    */
    private import OresatBusSubsystems::*;
    private import OresatBusRequirements::*;

    part def OresatProductLine {
        doc /* Top-level OreSat product line: the three satellites built from the shared card bus. */
        part oresat0 : OreSat0;
        part oresat05 : OreSat05;
        part oresat1 : OreSat1;
        satisfy requirement : FrameStandardReq;
        satisfy requirement : FrameScalingReq;
    }
}

library package TbdMetadata {
    doc /* To-be-determined markers: every rsysdsl escape hatch carries a reason, an optional owner and the design phase (concept, preliminary, detailed, release) by which it must be resolved. */
    private import ScalarValues::*;

    metadata def TBD {
        doc /* category: unit | value | element | channel | custom_unit; resolveBy: concept | preliminary | detailed | release. */
        attribute category : String;
        attribute reason : String;
        attribute owner : String;
        attribute resolveBy : String;
    }
}
