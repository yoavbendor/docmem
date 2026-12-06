package OresatBusTypes {
    doc /* Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every OreSat satellite. */
    private import ScalarValues::*;
    private import SI::*;

    item def CanFrame {
        doc /* CAN frame exchanged between OreSat cards on the CAN bus (C3 is the bus source). */
        attribute bitRate : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CAN bit rate is not stated in the sources";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* RF signal carried between the C3 radio and the end-card antenna. */
        attribute carrierFrequency : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "carrier is defined per radio on the parts";
                resolveBy = "detailed";
            }
        }
    }

    port def CanPort {
        doc /* Directed CAN port (source side of a CAN link). */
        out item 'frame' : CanFrame;
    }

    port def RfPort {
        doc /* Directed RF port (source side of a radio link). */
        out item signal : RfSignal;
    }

    interface def CanLink {
        doc /* Typed CAN bus link between cards. */
        end source : CanPort;
        end sink : ~CanPort;
    }

    interface def RfLink {
        doc /* Typed radio link between the C3 and the end-card antenna. */
        end source : RfPort;
        end sink : ~RfPort;
    }
}

package OresatBusRequirements {
    doc /* Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat sources, with document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'REQ-BUS-001'> BusStructureReq {
        doc /* The OreSat structure shall comply with the CubeSat Developer's Specification v13 or later. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"OreSat structure is compliant to the\"";
        }
        attribute minRevision : Real default 13.0 {
            doc /* Source: OreSat bus subsystems (line 67): "v13 and later" */
        }
        attribute measuredRevision : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { minRevision <= measuredRevision }
    }

    requirement def <'REQ-SOL-001'> SolarFaceReq {
        doc /* Each 1U face of the OreSat structure can carry at most a single solar module. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"Each 1U face of the OreSat structure can have a single solar module\"";
        }
        attribute maxModulesPerFace : Real default 1.0 {
            doc /* Source: OreSat bus subsystems (line 67): "can have a single solar module" */
        }
        attribute modulesPerFace : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { modulesPerFace <= maxModulesPerFace }
    }

    requirement def <'REQ-ADCS-001'> ReactionWheelReq {
        doc /* The ADCS shall control satellite pointing with reaction wheels (design count stated, no minimum). */
        @TbdMetadata::TBD {
            category = "element";
            reason = "the source states the design count (4) but no minimum requirement value";
            resolveBy = "preliminary";
        }
        @Rationale {
            text = "Source: Attitude Control System (ACS) (line 189): \"We use 4 reaction wheels to precisely control which way OreSat is pointed\"";
        }
        attribute minReactionWheels : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "minimum wheel count is not stated as a requirement; the source gives only the design count of 4";
                resolveBy = "detailed";
            }
        }
        attribute reactionWheels : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { reactionWheels >= minReactionWheels }
    }
}

package OresatBusSubsystems {
    doc /* Layer 3 (`OresatBusSubsystems`): one part definition per OreSat bus card or structure element, reused by all three satellites. */
    private import OresatBusTypes::*;
    private import ScalarValues::*;
    private import SI::*;

    part def Frame {
        doc /*
            Structure: anodized Aluminum frame bolted together from 4 outer frames.
            Provenance: OreSat bus subsystems (line 67)
        */
        satisfy requirement : OresatBusRequirements::BusStructureReq;
    }

    part def EndCard {
        doc /*
            +/- Z end card: top and bottom card slots holding the deployable tri-band turnstile antenna.
            Provenance: THANK YOU (line 99); OreSat bus subsystems (line 67)
        */
        attribute uhfFrequency : Real default 436.5e6 [Hz] {
            doc /* Source: THANK YOU (line 99): "UHF @ 436.5 MHz" */
        }
        attribute lBandFrequency : Real default 1.265e9 [Hz] {
            doc /* Source: THANK YOU (line 99): "L band @ 1.265 GHz" */
        }
        attribute l1BandFrequency : Real default 1.575e9 [Hz] {
            doc /* Source: THANK YOU (line 99): "L1 band @ 1.575 GHz" */
        }
        port rfIn : ~RfPort;
    }

    part def EndCap {
        doc /*
            +/- Z end cap: outer board that usually carries the magnetometers.
            Provenance: OreSat bus subsystems (line 67)
        */
        part magnetometer[2] : Magnetometer {
            doc /* Source: Attitude Determination System (ADS) (line 147): "2x Memsic HMC3883A magnetometers are on each End Cap" */
        }
    }

    part def Magnetometer {
        doc /*
            Memsic HMC3883A magnetometer.
            Provenance: Attitude Determination System (ADS) (line 147)
        */
    }

    part def SolarModule {
        doc /*
            Solar module: two GaAs cells with an on-board maximum power point tracker.
            Provenance: OreSat bus subsystems (line 67)
        */
        attribute powerFullSun : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun" */
        }
        attribute cellEfficiency : Real default 0.3 {
            doc /* Source: OreSat bus subsystems (line 67): "two 30% efficient GaAs solar cells" */
        }
        port canIn : ~CanPort;
        satisfy requirement : OresatBusRequirements::SolarFaceReq;
    }

    part def BatteryCard {
        doc /*
            Battery card: two independent 2S1P 18650 Li-ion packs with fuel gauging.
            Energy: 37 Wh converted to J (37 x 3600 = 133200 J). THANK YOU (line 99) gives 38 Wh for battery card v3.0 (2 x 2.6 Ah).
            Provenance: OreSat bus subsystems (line 67)
        */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute energyCapacity : Real default 133200.0 [J] {
            doc /* Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh" */
        }
        port canIn : ~CanPort;
    }

    part def C3 {
        doc /*
            C3 onboard computer: Cortex M4 with 16 GB eMMC, watchdog, deployment circuits, UHF transceiver and L band receiver.
            Receivers: a primary L band receiver and a secondary UHF receiver (Provenance: 2022-10-23: Mission Update (line 175)).
            Provenance: OreSat bus subsystems (line 67)
        */
        port canOut : CanPort;
        port rfOut : RfPort;
    }

    part def StarTracker {
        doc /*
            Star tracker card: camera plus Linux processor running openstartracker.
            Provenance: Attitude Determination System (ADS) (line 147)
        */
        port canIn : ~CanPort;
    }

    part def GpsCard {
        doc /*
            SDR GPS receiver card (Octavo OSD335x-SM running Linux).
            Provenance: THANK YOU (line 99)
        */
        port canIn : ~CanPort;
    }

    part def AdcsCard {
        doc /*
            ADCS card: IMU and magnetometer read-out; drives the reaction wheels.
            Provenance: Attitude Control System (ACS) (line 189)
        */
        port canIn : ~CanPort;
        satisfy requirement : OresatBusRequirements::ReactionWheelReq;
    }

    part def ReactionWheel {
        doc /*
            Reaction wheel with its own motor control board.
            Provenance: Attitude Control System (ACS) (line 189)
        */
        port canIn : ~CanPort;
    }

    part def DxWifiCard {
        doc /*
            DxWiFi long-distance WiFi experiment card.
            Provenance: Mission 1: OreSat Live (line 1)
        */
        attribute demonstratedRange : Real default 125000.0 [m] {
            doc /* Source: Mission 1: OreSat Live (line 1): "Our record so far: 125 km" */
        }
        port canIn : ~CanPort;
    }

    part def CfcSensor {
        doc /*
            CFC sensor (short wave infrared camera), hosted under the CFC processor.
            Provenance: Oregon's Second Satellite! (line 49)
        */
    }

    part def CfcProcessor {
        doc /*
            CFC processor card that controls the CFC camera and cooler, with the CFC sensor as child.
            Provenance: Cirrus Flux Cam mission (line 247)
        */
        part cfcSensor : CfcSensor;
        port canIn : ~CanPort;
    }

    part def DiodeTest {
        doc /*
            Diode test card (OreSat0.5 only).
            Provenance: OreSat0.5 cards.csv (Rows, line 3)
        */
        port canIn : ~CanPort;
    }

    part def OreSat0 {
        doc /*
            OreSat0 (1U): cards from the OreSat0 cards.csv. C3 processor per cards.csv is octavo; the C3 page says Cortex M4.
            Provenance: THANK YOU (line 99); OreSat0 cards.csv (Rows, line 3)
        */
        attribute cubesatSizeU : Real default 1.0 {
            doc /* Source: THANK YOU (line 99): "1U OreSat frame" */
        }
        attribute orbitAltitude : Real default 525000.0 [m] {
            doc /* Source: OreSat0 (line 1): "525 km sun synchronous low earth orbit" */
        }
        attribute altitude202408 : Real default 370000.0 [m] {
            doc /* Source: 2024-08-01: Mission Update (line 185): "We're now down to 370 km" */
        }
        part 'frame' : Frame;
        part endCard : EndCard;
        part endCap[2] : EndCap;
        part c3 : C3;
        part battery : BatteryCard;
        part solarModule[4] : SolarModule;
        part starTracker : StarTracker;
        part gps : GpsCard;
        part adcs : AdcsCard;
        part dxwifi : DxWifiCard;
        interface c3ToBattery : CanLink connect c3.canOut to battery.canIn;
        interface c3ToSolar1 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar2 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar3 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar4 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToStarTracker : CanLink connect c3.canOut to starTracker.canIn;
        interface c3ToGps : CanLink connect c3.canOut to gps.canIn;
        interface c3ToAdcs : CanLink connect c3.canOut to adcs.canIn;
        interface c3ToDxwifi : CanLink connect c3.canOut to dxwifi.canIn;
        interface c3ToEndCard : RfLink connect c3.rfOut to endCard.rfIn;
    }

    part def OreSat05 {
        doc /*
            OreSat0.5 (2U): cards from the OreSat0.5 cards.csv (solar_1..6, rw_1..4, cfc_processor with cfc_sensor, diode_test).
            Provenance: Oregon's Second Satellite! (line 49); OreSat0.5 cards.csv (Rows, line 3)
        */
        attribute cubesatSizeU : Real default 2.0 {
            doc /* Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat" */
        }
        attribute orbitAltitude : Real default 510000.0 [m] {
            doc /* Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit" */
        }
        part 'frame' : Frame;
        part endCard[2] : EndCard;
        part endCap[2] : EndCap;
        part c3 : C3;
        part battery : BatteryCard;
        part solarModule[6] : SolarModule;
        part starTracker : StarTracker;
        part gps : GpsCard;
        part adcs : AdcsCard;
        part dxwifi : DxWifiCard;
        part reactionWheel[4] : ReactionWheel;
        part cfcProcessor : CfcProcessor;
        part diodeTest : DiodeTest;
        interface c3ToBattery : CanLink connect c3.canOut to battery.canIn;
        interface c3ToSolar1 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar2 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar3 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar4 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar5 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar6 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToStarTracker : CanLink connect c3.canOut to starTracker.canIn;
        interface c3ToGps : CanLink connect c3.canOut to gps.canIn;
        interface c3ToAdcs : CanLink connect c3.canOut to adcs.canIn;
        interface c3ToDxwifi : CanLink connect c3.canOut to dxwifi.canIn;
        interface c3ToWheel1 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToWheel2 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToWheel3 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToWheel4 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToCfcProcessor : CanLink connect c3.canOut to cfcProcessor.canIn;
        interface c3ToDiodeTest : CanLink connect c3.canOut to diodeTest.canIn;
        interface c3ToEndCard : RfLink connect c3.rfOut to endCard.rfIn;
    }

    part def OreSat1 {
        doc /*
            OreSat1 (2U, called OreSat on its page): cards from the OreSat1 cards.csv. Processors differ from OreSat0.5: battery_1, solar_1..6 and adcs run on MCXN in cards.csv.
            Provenance: OreSat (line 1); OreSat1 cards.csv (Rows, line 3)
        */
        attribute cubesatSizeU : Real default 2.0 {
            doc /* Source: OreSat (line 1): "OreSat is a 2U CubeSat" */
        }
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "OreSat (line 1) gives no orbit altitude, only 'low earth orbit (LEO)'; the Mission 1 page's '400 km long selfie stick' is not an explicit orbit altitude";
                resolveBy = "detailed";
            }
        }
        part 'frame' : Frame;
        part endCard[2] : EndCard;
        part endCap[2] : EndCap;
        part c3 : C3;
        part battery : BatteryCard;
        part solarModule[6] : SolarModule;
        part starTracker : StarTracker;
        part gps : GpsCard;
        part adcs : AdcsCard;
        part dxwifi : DxWifiCard;
        part reactionWheel[4] : ReactionWheel;
        part cfcProcessor : CfcProcessor;
        interface c3ToBattery : CanLink connect c3.canOut to battery.canIn;
        interface c3ToSolar1 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar2 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar3 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar4 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar5 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToSolar6 : CanLink connect c3.canOut to solarModule.canIn;
        interface c3ToStarTracker : CanLink connect c3.canOut to starTracker.canIn;
        interface c3ToGps : CanLink connect c3.canOut to gps.canIn;
        interface c3ToAdcs : CanLink connect c3.canOut to adcs.canIn;
        interface c3ToDxwifi : CanLink connect c3.canOut to dxwifi.canIn;
        interface c3ToWheel1 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToWheel2 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToWheel3 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToWheel4 : CanLink connect c3.canOut to reactionWheel.canIn;
        interface c3ToCfcProcessor : CanLink connect c3.canOut to cfcProcessor.canIn;
        interface c3ToEndCard : RfLink connect c3.rfOut to endCard.rfIn;
    }
}

package OresatBusContext {
    doc /* Layer 4 (`OresatBusContext`): the single top-level context composing the three OreSat satellites. */
    private import OresatBusTypes::*;
    private import OresatBusSubsystems::*;

    part def OresatProductLine {
        doc /* OreSat product line: OreSat0 (1U), OreSat0.5 (2U) and OreSat1 (2U) built from one OreSat bus. */
        part oresat0 : OreSat0;
        part oresat05 : OreSat05;
        part oresat1 : OreSat1;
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
