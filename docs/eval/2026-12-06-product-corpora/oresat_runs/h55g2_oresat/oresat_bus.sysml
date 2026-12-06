package OresatBusTypes {
    doc /* STEP 1 of 4 — Layer 1 (`OresatBusTypes`): ports, items and bus interfaces shared by every OreSat card. */
    private import ScalarValues::*;
    private import SI::*;

    abstract interface def OresatBusChannel {
        doc /* Abstract parent of the OreSat bus channels (CAN data bus and radio links). */
    }

    item def CanSignal {
        doc /* Payload carried on the CAN bus between OreSat cards. */
        attribute bitrate : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CAN bitrate is not stated in the sources";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* Payload carried on a radio link (carrier frequency). */
        attribute carrier : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "carrier frequency is set per link and not stated in the sources";
                resolveBy = "detailed";
            }
        }
    }

    port def CanPort {
        doc /* CAN bus port (one per card on the data bus). */
        out item 'frame' : CanSignal;
    }

    port def RfPort {
        doc /* Radio port (UHF / L band links to the deployable antenna). */
        out item signal : RfSignal;
    }

    interface def CanBusLink :> OresatBusChannel {
        doc /* CAN bus link between cards. */
        end source : CanPort;
        end sink : ~CanPort;
    }

    interface def RadioLink :> OresatBusChannel {
        doc /* Radio link from the C3 transceiver to the deployable antenna. */
        end source : RfPort;
        end sink : ~RfPort;
    }
}

package OresatBusRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat sources. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'OREBUS-REQ-001'> OresatHeritageReq {
        doc /* OreSat0 flies to test all critical subsystems; the source gives no count of them. */
        @TbdMetadata::TBD {
            category = "element";
            reason = "the source gives no count of critical subsystems to test";
            resolveBy = "preliminary";
        }
        @Rationale {
            text = "Source: OreSat0 (line 1): \"sole purpose to test all of our critical subsystems\"";
        }
        attribute requiredSubsystems : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no count of critical subsystems is stated in the source";
                resolveBy = "detailed";
            }
        }
        attribute testedSubsystems : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { testedSubsystems >= requiredSubsystems }
    }

    requirement def <'OREBUS-REQ-002'> StructureComplianceReq {
        doc /* OreSat structure is compliant with the CubeSat Developer's Specification, v13 and later. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 89): \"v13 and later\"";
        }
        attribute specRevision : Real default 13.0 {
            doc /* Source: OreSat bus subsystems (line 89): "v13 and later" */
        }
        attribute measuredRevision : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredRevision >= specRevision }
    }

    requirement def <'OREBUS-REQ-003'> TechDemoReq {
        doc /* OreSat0.5 is a technology demonstration of two primary systems (ADCS and the CFC SWIR sensor). */
        @Rationale {
            text = "Source: Oregon's Second Satellite! (line 49): \"technology demonstration for two of our primary systems\"";
        }
        attribute demoSystems : Real default 2.0 {
            doc /* Source: Oregon's Second Satellite! (line 49): "technology demonstration for two of our primary systems" */
        }
        attribute demonstratedSystems : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { demonstratedSystems >= demoSystems }
    }
}

package OresatBusSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): card blueprints (defined once, reused) and the three satellites. */
    private import OresatBusTypes::*;
    private import ScalarValues::*;
    private import SI::*;

    part def OresatFrame {
        doc /* OreSat bus structure (aluminum card-cage frames, shared by all three satellites). */
        satisfy requirement : OresatBusRequirements::StructureComplianceReq;
    }

    part def C3Card {
        doc /* C3 onboard computer card (ARM Cortex M4 with UHF transceiver and L band receiver). */
        attribute storage : Real default 16.0 [CustomUnitMetadata::GB] {
            doc /* Source: OreSat bus subsystems (line 89): "16 GB eMMC memory" */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "gigabyte: not an SI base unit";
                resolveBy = "detailed";
            }
        }
        port canOut : CanPort;
        port uhfOut : RfPort;
    }

    part def BatteryCard {
        doc /* Battery card (two independent 2S1P packs of 18650 cells). */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 89): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute energy : Real default 37.0 [CustomUnitMetadata::Wh] {
            doc /* Source: OreSat bus subsystems (line 89): "5.2 Ah = 37 Wh" */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "watt-hour: not an SI base unit";
                resolveBy = "detailed";
            }
        }
        port canIn : ~CanPort;
    }

    part def SolarModule {
        doc /* Solar module (one per 1U face; GaAs cells with on-board MPPT). */
        attribute powerFullSun : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 89): "We get about 2 watts/module in full sun." */
        }
    }

    part def StarTrackerCard {
        doc /* Star tracker card (ON Semi AR0134 camera running openstartracker). */
        port canIn : ~CanPort;
    }

    part def GpsCard {
        doc /* SDR GPS receiver card (Maxim MAX2771 SDR GPS IC). */
        port canIn : ~CanPort;
    }

    part def AdcsCard {
        doc /* ACS card (6 DOF IMU and magnetometer circuitry; drives the magnetorquers). */
        port canIn : ~CanPort;
    }

    part def ReactionWheelCard {
        doc /* Reaction wheel with its custom motor-control board. */
    }

    part def DxWifiCard {
        doc /* DxWiFi long-distance WiFi experiment card (Atheros AR9271 with Qorvo power amp). */
        port canIn : ~CanPort;
    }

    part def CfcProcessorCard {
        doc /* CFC processor card (controls the Cirrus Flux Camera and its cooler). */
        port canIn : ~CanPort;
    }

    part def CfcSensorCard {
        doc /* CFC SWIR sensor (short wave infrared camera). */
    }

    part def DiodeTestCard {
        doc /* Diode test card (OreSat0.5 only, per its cards.csv). */
    }

    part def EndCard {
        doc /* +Z end card: deployable tri-band turnstile antenna. Listed for OreSat0 only. */
        attribute uhfFrequency : Real default 436500000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz" */
        }
        attribute lBandFrequency : Real default 1265000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz" */
        }
        attribute l1Frequency : Real default 1575000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz" */
        }
        port uhfIn : ~RfPort;
    }

    part def EndCap {
        doc /* +Z / -Z end cap (two HMC3883A magnetometers each). Listed for OreSat0 only. */
    }

    part def AttitudeSystem {
        doc /* Attitude determination and control group of the 2U satellites: ADCS card, star tracker, GPS and four reaction wheels. */
        part adcs : AdcsCard;
        part starTracker : StarTrackerCard;
        part gps : GpsCard;
        part reactionWheel[4] : ReactionWheelCard {
            doc /* Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels" */
        }
    }

    part def CfcPayload {
        doc /* CFC payload group (processor and SWIR sensor). */
        part cfcProcessor : CfcProcessorCard;
        part cfcSensor : CfcSensorCard;
    }

    abstract part def OresatSatellite {
        doc /* Common base of the OreSat satellites (one per product). Altitude and form factor vary by satellite. */
        attribute altitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by satellite; each satellite redefines it";
                resolveBy = "detailed";
            }
        }
        attribute formFactorU : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by satellite; each satellite redefines it";
                resolveBy = "detailed";
            }
        }
    }

    part def OreSat0 :> OresatSatellite {
        doc /* OreSat0: 1U satellite (no reaction wheels or CFC on its cards.csv). */
        attribute :>> altitude default 525000.0 [m] {
            doc /* Source: OreSat0 (line 1): "It was launched to a 525 km sun synchronous low earth orbit" */
        }
        attribute :>> formFactorU default 1.0 {
            doc /* Source: OreSat0 (line 1): "a 1U CubeSat" */
        }
        part 'frame' : OresatFrame;
        part c3 : C3Card;
        part solar[4] : SolarModule {
            doc /* Source: OreSat bus subsystems (line 89): "Each 1U face of the OreSat structure can have a single solar module." */
        }
        part battery : BatteryCard;
        part starTracker : StarTrackerCard;
        part gps : GpsCard;
        part adcs : AdcsCard;
        part dxwifi : DxWifiCard;
        part endCard : EndCard;
        part endCap : EndCap;
        interface c3ToBattery : CanBusLink connect c3.canOut to battery.canIn;
        interface c3ToAdcs : CanBusLink connect c3.canOut to adcs.canIn;
        interface c3ToStarTracker : CanBusLink connect c3.canOut to starTracker.canIn;
        interface c3ToGps : CanBusLink connect c3.canOut to gps.canIn;
        interface c3ToDxWifi : CanBusLink connect c3.canOut to dxwifi.canIn;
        interface c3ToEndCardUhf : RadioLink connect c3.uhfOut to endCard.uhfIn;
        satisfy requirement : OresatBusRequirements::OresatHeritageReq;
    }

    part def OreSat05 :> OresatSatellite {
        doc /* OreSat0.5: 2U satellite (technology demonstration of ADCS and CFC). */
        attribute :>> altitude default 510000.0 [m] {
            doc /* Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit" */
        }
        attribute :>> formFactorU default 2.0 {
            doc /* Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat" */
        }
        part 'frame' : OresatFrame;
        part c3 : C3Card;
        part solar[6] : SolarModule {
            doc /* Source: Rows (line 21): "solar_6" (OreSat0.5 cards.csv lists solar_1..solar_6) */
        }
        part battery : BatteryCard;
        part dxwifi : DxWifiCard;
        part attitude : AttitudeSystem;
        part cfc : CfcPayload;
        part diodeTest : DiodeTestCard;
        interface c3ToBattery : CanBusLink connect c3.canOut to battery.canIn;
        interface c3ToDxWifi : CanBusLink connect c3.canOut to dxwifi.canIn;
        interface c3ToAdcs : CanBusLink connect c3.canOut to attitude.adcs.canIn;
        interface c3ToStarTracker : CanBusLink connect c3.canOut to attitude.starTracker.canIn;
        interface c3ToGps : CanBusLink connect c3.canOut to attitude.gps.canIn;
        interface c3ToCfcProcessor : CanBusLink connect c3.canOut to cfc.cfcProcessor.canIn;
        satisfy requirement : OresatBusRequirements::TechDemoReq;
    }

    part def OreSat1 :> OresatSatellite {
        doc /* OreSat1: 2U flagship satellite (called 'OreSat' on its page). Altitude is not stated in the sources. */
        attribute :>> altitude {
            @TbdMetadata::TBD {
                category = "value";
                reason = "OreSat1 orbit altitude is not stated in the sources";
                resolveBy = "detailed";
            }
        }
        attribute :>> formFactorU default 2.0 {
            doc /* Source: Bringing Space to oregon (line 49): "OreSat is a 2U CubeSat" */
        }
        part 'frame' : OresatFrame;
        part c3 : C3Card;
        part solar[6] : SolarModule {
            doc /* Source: Rows (line 21): "solar_6" (OreSat1 cards.csv lists solar_1..solar_6) */
        }
        part battery : BatteryCard;
        part dxwifi : DxWifiCard;
        part attitude : AttitudeSystem;
        part cfc : CfcPayload;
        interface c3ToBattery : CanBusLink connect c3.canOut to battery.canIn;
        interface c3ToDxWifi : CanBusLink connect c3.canOut to dxwifi.canIn;
        interface c3ToAdcs : CanBusLink connect c3.canOut to attitude.adcs.canIn;
        interface c3ToStarTracker : CanBusLink connect c3.canOut to attitude.starTracker.canIn;
        interface c3ToGps : CanBusLink connect c3.canOut to attitude.gps.canIn;
        interface c3ToCfcProcessor : CanBusLink connect c3.canOut to cfc.cfcProcessor.canIn;
    }
}

package OresatBusContext {
    doc /* STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing the OreSat product line. */
    private import OresatBusTypes::*;
    private import OresatBusSubsystems::*;

    part def OresatBusSystem {
        doc /* Top-level OreSat product line context: the three satellites built from the shared card bus. */
        part oresat0 : OreSat0;
        part oresat05 : OreSat05;
        part oresat1 : OreSat1;
    }
}

library package CustomUnitMetadata {
    doc /* Auto-generated declarations for custom units referenced by `custom_unit` TBDs so models pass strict OMG stdlib validation while tracking each non-SI unit in the TBD ledger. */
    private import MeasurementReferences::*;

    attribute GB : MeasurementUnit;

    attribute Wh : MeasurementUnit;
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
