package OresatBusTypes {
    doc /* Layer 1 (`OresatBusTypes`): ports and interfaces of the OreSat card-cage bus. */
    private import ScalarValues::*;
    private import SI::*;

    item def CanFrame {
        doc /* CAN frame carried between the C3 and the other cards on the card-cage bus. */
        attribute bitRate : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CAN bit rate is not stated in any source";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* RF signal carried through the backplane between radios and antennas. */
        attribute carrier : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "carrier is set per link, see EndCard";
                resolveBy = "detailed";
            }
        }
    }

    port def CanPort {
        doc /* CAN node port (directed; cards receive through Conjugated<CanPort>). */
        out item 'frame' : CanFrame;
    }

    port def RfPort {
        doc /* RF port (directed; antennas receive through Conjugated<RfPort>). */
        out item signal : RfSignal;
    }

    interface def CanLink {
        doc /* CAN link between the C3 and a card node. */
        end source : CanPort;
        end sink : ~CanPort;
    }

    interface def RfLink {
        doc /* RF link through the backplane to an antenna. */
        end source : RfPort;
        end sink : ~RfPort;
    }
}

package OresatBusRequirements {
    doc /* Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat bus sources. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'OB-REQ-001'> CubeSatComplianceReq {
        doc /* OreSat structure must comply with the CubeSat Developer's Specification revision 13 or later. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"OreSat structure is compliant to the [CubeSat Developer's Specification](https://www.cubesat.org/cubesatinfo) v13 and later.\"";
        }
        attribute minSpecRevision : Real default 13.0 {
            doc /* Source: OreSat bus subsystems (line 67): "v13 and later" */
        }
        attribute measuredSpecRevision : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredSpecRevision >= minSpecRevision }
    }

    requirement def <'OB-REQ-002'> SolarModuleFaceLimitReq {
        doc /* Each 1U face of the structure can carry at most a single solar module. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"Each 1U face of the OreSat structure can have a single solar module.\"";
        }
        attribute maxModulesPerFace : Real default 1.0 {
            doc /* Source: OreSat bus subsystems (line 67): "Each 1U face of the OreSat structure can have a single solar module." */
        }
        attribute modulesPerFace : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { modulesPerFace <= maxModulesPerFace }
    }
}

package OresatBusSubsystems {
    doc /*
        Layer 3 (`OresatBusSubsystems`): card and module part definitions, each defined once and reused,
        plus the three satellites that compose them (OreSat0, OreSat0.5, OreSat1).
    */
    private import OresatBusTypes::*;
    private import ScalarValues::*;
    private import SI::*;

    part def OresatFrame {
        doc /* Structure frame (anodized aluminium frames bolted together). Provenance: OreSat bus subsystems. */
        satisfy requirement : OresatBusRequirements::CubeSatComplianceReq;
        satisfy requirement : OresatBusRequirements::SolarModuleFaceLimitReq;
    }

    part def C3Card {
        doc /* C3 onboard computer card (UHF transceiver, L band receiver). Provenance: OreSat bus subsystems. */
        port can : CanPort;
        port rfUhf : RfPort;
    }

    part def BatteryCard {
        doc /* Battery card (two battery packs). Provenance: OreSat bus subsystems. */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute energyCapacity : Real default 133200.0 [J] {
            doc /* Source: OreSat bus subsystems (line 67): "5.2 Ah = 37 Wh" (37 Wh = 133200 J; the OreSat0 page gives 38 Wh) */
        }
        port can : ~CanPort;
    }

    part def SolarModule {
        doc /* Solar module card (one per 1U face). Provenance: OreSat bus subsystems. */
        attribute cellEfficiency : Real default 0.30 {
            doc /* Source: OreSat bus subsystems (line 67): "two 30% efficient GaAs solar cells" */
        }
        attribute fullSunPower : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun." */
        }
        port can : ~CanPort;
    }

    part def StarTrackerCard {
        doc /* Star tracker card (camera for star pattern attitude). Provenance: Attitude Determination System (ADS). */
        port can : ~CanPort;
    }

    part def GpsCard {
        doc /* SDR GPS card. Provenance: Attitude Determination System (ADS). */
        port can : ~CanPort;
    }

    part def AdcsCard {
        doc /* ACS card (IMU and magnetometer interface). Provenance: Attitude Control System (ACS). */
        port can : ~CanPort;
    }

    part def ReactionWheel {
        doc /* Reaction wheel card (one per wheel). Provenance: Attitude Control System (ACS). */
        port can : ~CanPort;
    }

    part def DxWifiCard {
        doc /* DxWiFi long-distance WiFi card. Provenance: OreSat Live mission. */
        port can : ~CanPort;
        port rf : RfPort;
    }

    part def CfcProcessorCard {
        doc /* CFC processor card, which hosts the CFC sensor. Provenance: Cirrus Flux Cam mission. */
        part cfcSensor : CfcSensor;
        port can : ~CanPort;
    }

    part def CfcSensor {
        doc /* CFC short wave infrared sensor (child of the CFC processor). Provenance: Cirrus Flux Cam mission. */
    }

    part def DiodeTestCard {
        doc /* Diode test card (OreSat0.5 only, per its cards.csv). Provenance: OreSat0.5 cards.csv. */
        port can : ~CanPort;
    }

    part def EndCard {
        doc /* +Z end card with deployable tri-band turnstile antenna. Provenance: OreSat bus subsystems. */
        attribute uhfFrequency : Real default 436500000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz" */
        }
        attribute lBandFrequency : Real default 1265000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "L band @ 1.265 GHz" */
        }
        attribute l1Frequency : Real default 1575000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "L1 band @ 1.575 GHz" */
        }
        port rf : ~RfPort;
    }

    part def Magnetometer {
        doc /* Magnetometer (HMC3883A). Provenance: Attitude Determination System (ADS). */
    }

    part def EndCap {
        doc /* End cap with two magnetometers. Provenance: OreSat0 page, Card 1 and End Cap list. */
        part magnetometer[2] : Magnetometer;
    }

    part def HelicalAntenna {
        doc /* Helical high gain antenna for OreSat1 video downlink. Provenance: OreSat Live mission. */
        port rf : ~RfPort;
    }

    abstract part def OresatBusSatellite {
        doc /*
            Common OreSat satellite class. Form factor and orbit differ per satellite, so they are TBD here
            and redefined on each satellite (OreSat0, OreSat05, OreSat1).
        */
        attribute formFactorU : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies per satellite: redefined on each satellite";
                resolveBy = "detailed";
            }
        }
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies per satellite: redefined on each satellite";
                resolveBy = "detailed";
            }
        }
    }

    part def OreSat0 :> OresatBusSatellite {
        doc /* OreSat0 (1U): flight heritage satellite. Provenance: OreSat0 page. */
        attribute :>> formFactorU default 1.0 {
            doc /* Source: OreSat0 › Flight Heritage, we want it (line 57): "a 1U CubeSat that provides" */
        }
        attribute :>> orbitAltitude default 525000.0 [m] {
            doc /* Source: OreSat0 › Flight Heritage, we want it (line 57): "It was launched to a 525 km sun synchronous low earth orbit" */
        }
        part 'frame' : OresatFrame;
        part c3 : C3Card;
        part battery1 : BatteryCard;
        part solar[4] : SolarModule;
        part starTracker1 : StarTrackerCard;
        part gps : GpsCard;
        part adcs : AdcsCard;
        part dxwifi : DxWifiCard;
        part endCard : EndCard;
        part endCap[2] : EndCap;
        interface c3ToBattery1 : CanLink connect c3.can to battery1.can;
        interface c3ToStarTracker1 : CanLink connect c3.can to starTracker1.can;
        interface c3ToGps : CanLink connect c3.can to gps.can;
        interface c3ToAdcs : CanLink connect c3.can to adcs.can;
        interface c3ToDxWifi : CanLink connect c3.can to dxwifi.can;
        interface c3ToSolar1 : CanLink connect c3.can to solar.can;
        interface c3ToSolar2 : CanLink connect c3.can to solar.can;
        interface c3ToSolar3 : CanLink connect c3.can to solar.can;
        interface c3ToSolar4 : CanLink connect c3.can to solar.can;
        interface uhfC3ToEndCard : RfLink connect c3.rfUhf to endCard.rf;
    }

    part def OreSat05 :> OresatBusSatellite {
        doc /* OreSat0.5 (2U): technology demonstration of ADCS and CFC. Provenance: OreSat0.5 page. */
        attribute :>> formFactorU default 2.0 {
            doc /* Source: OreSat0.5 (line 1): "OreSat0.5 is a 2U CubeSat that is a technology demonstration" */
        }
        attribute :>> orbitAltitude default 510000.0 [m] {
            doc /* Source: OreSat0.5 (line 1): "deployed into a 510 km sun synchronous low earth orbit" */
        }
        part 'frame' : OresatFrame;
        part c3 : C3Card;
        part battery1 : BatteryCard;
        part solar[6] : SolarModule;
        part starTracker1 : StarTrackerCard;
        part gps : GpsCard;
        part adcs : AdcsCard;
        part dxwifi : DxWifiCard;
        part reactionWheel[4] : ReactionWheel;
        part cfcProcessor : CfcProcessorCard;
        part diodeTest : DiodeTestCard;
        part endCard : EndCard;
        part endCap[2] : EndCap;
        interface c3ToBattery1 : CanLink connect c3.can to battery1.can;
        interface c3ToStarTracker1 : CanLink connect c3.can to starTracker1.can;
        interface c3ToGps : CanLink connect c3.can to gps.can;
        interface c3ToAdcs : CanLink connect c3.can to adcs.can;
        interface c3ToDxWifi : CanLink connect c3.can to dxwifi.can;
        interface c3ToSolar1 : CanLink connect c3.can to solar.can;
        interface c3ToSolar2 : CanLink connect c3.can to solar.can;
        interface c3ToSolar3 : CanLink connect c3.can to solar.can;
        interface c3ToSolar4 : CanLink connect c3.can to solar.can;
        interface c3ToSolar5 : CanLink connect c3.can to solar.can;
        interface c3ToSolar6 : CanLink connect c3.can to solar.can;
        interface c3ToRw1 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToRw2 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToRw3 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToRw4 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToCfcProcessor : CanLink connect c3.can to cfcProcessor.can;
        interface c3ToDiodeTest : CanLink connect c3.can to diodeTest.can;
        interface uhfC3ToEndCard : RfLink connect c3.rfUhf to endCard.rf;
    }

    part def OreSat1 :> OresatBusSatellite {
        doc /* OreSat1 (2U): Cirrus Flux Camera and OreSat Live mission. Provenance: OreSat1 page. */
        attribute :>> formFactorU default 2.0 {
            doc /* Source: OreSat (line 1): "OreSat is a 2U CubeSat that will be deployed into low earth orbit" */
        }
        attribute :>> orbitAltitude {
            doc /* TBD: no orbit altitude for OreSat1 in the sources ("400 km" appears only in the mission tagline). */
            @TbdMetadata::TBD {
                category = "value";
                reason = "OreSat1 orbit altitude not stated in the sources";
                resolveBy = "detailed";
            }
        }
        part 'frame' : OresatFrame;
        part c3 : C3Card;
        part battery1 : BatteryCard;
        part solar[6] : SolarModule;
        part starTracker1 : StarTrackerCard;
        part gps : GpsCard;
        part adcs : AdcsCard;
        part dxwifi : DxWifiCard;
        part reactionWheel[4] : ReactionWheel;
        part cfcProcessor : CfcProcessorCard;
        part helicalAntenna : HelicalAntenna;
        part endCard : EndCard;
        part endCap[2] : EndCap;
        interface c3ToBattery1 : CanLink connect c3.can to battery1.can;
        interface c3ToStarTracker1 : CanLink connect c3.can to starTracker1.can;
        interface c3ToGps : CanLink connect c3.can to gps.can;
        interface c3ToAdcs : CanLink connect c3.can to adcs.can;
        interface c3ToDxWifi : CanLink connect c3.can to dxwifi.can;
        interface c3ToSolar1 : CanLink connect c3.can to solar.can;
        interface c3ToSolar2 : CanLink connect c3.can to solar.can;
        interface c3ToSolar3 : CanLink connect c3.can to solar.can;
        interface c3ToSolar4 : CanLink connect c3.can to solar.can;
        interface c3ToSolar5 : CanLink connect c3.can to solar.can;
        interface c3ToSolar6 : CanLink connect c3.can to solar.can;
        interface c3ToRw1 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToRw2 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToRw3 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToRw4 : CanLink connect c3.can to reactionWheel.can;
        interface c3ToCfcProcessor : CanLink connect c3.can to cfcProcessor.can;
        interface uhfC3ToEndCard : RfLink connect c3.rfUhf to endCard.rf;
        interface dxwifiToHelical : RfLink connect dxwifi.rf to helicalAntenna.rf;
    }
}

package OresatBusContext {
    doc /* Layer 4 (`OresatBusContext`): the single top-level context, the OreSat product line. */
    private import OresatBusTypes::*;
    private import OresatBusSubsystems::*;

    part def OresatBusSystem {
        doc /* Top-level OreSat product line built from one modular card bus: OreSat0 (1U), OreSat0.5 (2U), OreSat1 (2U). */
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
