package OresatBusTypes {
    doc /* STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    item def CanFrame {
        doc /*
            CAN bus frame exchanged between cards on the OreSat backplane.
            Sources say cards talk over CAN but give no bit rate, so it stays TBD.
        */
        attribute bitRate : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CAN bit rate not stated in any source";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* Radio signal exchanged between the C3 radio and the end-card antenna. */
        attribute carrier : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "carrier is per antenna; no single carrier stated for the C3 link";
                resolveBy = "detailed";
            }
        }
    }

    port def CanPort {
        doc /* CAN bus port (directed output; receivers use `Conjugated<CanPort>`). */
        out item 'frame' : CanFrame;
    }

    port def RfPort {
        doc /* Radio port (directed output; receivers use `Conjugated<RfPort>`). */
        out item signal : RfSignal;
    }

    interface def CanBusLink {
        doc /* Typed interface carrying CAN frames between cards. */
        end source : CanPort;
        end sink : ~CanPort;
    }

    interface def RfLink {
        doc /* Typed interface carrying radio signals. */
        end source : RfPort;
        end sink : ~RfPort;
    }
}

package OresatBusRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`OresatBusRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'OB-REQ-001'> BusScalabilityReq {
        doc /* OreSat structure can be scaled from 1U to 3U. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"can be scaled from 1U to 3U\"";
        }
        attribute maxSizeU : Real default 3.0 {
            doc /* Source: OreSat bus subsystems (line 67): "can be scaled from 1U to 3U" */
        }
        attribute sizeU : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { sizeU <= maxSizeU }
    }

    requirement def <'OB-REQ-002'> SpecComplianceReq {
        doc /* OreSat structure is compliant to the CubeSat Developer's Specification v13 and later. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"v13 and later\"";
        }
        attribute minSpecVersion : Real default 13.0 {
            doc /* Source: OreSat bus subsystems (line 67): "v13 and later" */
        }
        attribute specVersion : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { minSpecVersion <= specVersion }
    }
}

package OresatBusSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable card and module definitions plus the three satellites. */
    private import OresatBusTypes::*;
    private import ScalarValues::*;
    private import SI::*;

    part def C3Card {
        doc /* C3 onboard computer card (CAN master, UHF radio). Provenance: OreSat bus subsystems (line 67). */
        port can : CanPort;
        port rf : RfPort;
    }

    part def BatteryCard {
        doc /*
            Battery card with two independent battery packs.
            Provenance: OreSat bus subsystems (line 67). THANK YOU (line 126) lists 38 Wh (2x 2.6 Ah); the bus page gives 37 Wh; 37 Wh is used.
        */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute energy : Real default 133200.0 [J] {
            doc /* Source: OreSat bus subsystems (line 67): "5.2 Ah = 37 Wh" (37 Wh x 3600 s/h = 133200 J) */
        }
        port can : ~CanPort;
    }

    part def SolarModule {
        doc /* Solar module mounted on one 1U face of the structure. Provenance: OreSat bus subsystems (line 67). */
        attribute fullSunPower : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun" */
        }
    }

    part def TurnstileAntenna {
        doc /* Deployable tri-band turnstile antenna on the +Z end card. Provenance: THANK YOU (line 126). */
        attribute uhfFrequency : Real default 436500000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz" */
        }
        attribute lBandFrequency : Real default 1265000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz" */
        }
        attribute l1Frequency : Real default 1575000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "L1 band @ 1.575 GHz" */
        }
    }

    part def EndCard {
        doc /* End card (top or bottom card slot) that holds the deployable antenna. Provenance: THANK YOU (line 126). */
        part antenna : TurnstileAntenna;
        port can : ~CanPort;
        port rf : ~RfPort;
    }

    part def Magnetometer {
        doc /* Magnetometer on an end cap (Memsic HMC3883A). Provenance: THANK YOU (line 126). */
    }

    part def EndCap {
        doc /* End cap board on the +Z or -Z face, carrying two magnetometers. Provenance: OreSat bus subsystems (line 67). */
        part magnetometer[2] : Magnetometer;
    }

    part def StarTrackerCard {
        doc /* Star tracker card (ON Semi AR0134 camera). Provenance: OreSat bus subsystems (line 119). */
        port can : ~CanPort;
    }

    part def GpsCard {
        doc /* SDR GPS receiver card (Maxim MAX2771). Provenance: OreSat bus subsystems (line 119). */
        port can : ~CanPort;
    }

    part def AcsCard {
        doc /* ACS card with IMU and magnetometer read-out. Provenance: THANK YOU (line 126). */
        attribute imuDof : Real default 6.0 {
            doc /* Source: THANK YOU (line 126): "6 DOF IMU" */
        }
        port can : ~CanPort;
    }

    part def ReactionWheel {
        doc /*
            Reaction wheel for attitude control. Count of 4 is a multiplicity on the ADCS usage.
            Provenance: OreSat bus subsystems (line 119): "We use 4 reaction wheels".
        */
    }

    part def Magnetorquer {
        doc /*
            Magnetorquer for attitude control. Count of 3 is a multiplicity on the ADCS usage.
            Provenance: OreSat bus subsystems (line 119): "using our 3 magnetorquers".
        */
    }

    part def DxWiFiCard {
        doc /* DxWiFi long-distance WiFi card. Provenance: OreSat Live mission (line 211). */
        attribute recordRange : Real default 125000.0 [m] {
            doc /* Source: Mission 1: OreSat live (Oregon's very own 400 km long selfie stick) › We coordinate a place and time (line 61): "Our record so far: 125 km" */
        }
        port can : ~CanPort;
    }

    part def CfcCard {
        doc /*
            Cirrus Flux Camera control card (camera and cooler). Count of 2 is a multiplicity.
            Provenance: Cirrus Flux Cam mission (line 247): "These two card controls the CFC camera and cooler."
        */
        port can : ~CanPort;
    }

    part def SwirCamera {
        doc /* Short wave infrared camera of the CFC payload. Provenance: Mission 2: CFC (line 1). */
    }

    part def OreSatLiveCamera {
        doc /* High-resolution USB camera with lens for the OreSat Live mission. Provenance: OreSat Live mission (line 211). */
    }

    part def HelicalAntenna {
        doc /* Helical high-gain antenna on the +Z face. Provenance: OreSat Live mission (line 211). */
    }

    abstract part def OreSatSatellite {
        doc /* Abstract OreSat satellite: shared size and orbit attributes, redefined per satellite. */
        attribute sizeU : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "size in U varies per satellite; set on each satellite";
                resolveBy = "detailed";
            }
        }
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "orbit altitude varies per satellite; set on each satellite";
                resolveBy = "detailed";
            }
        }
    }

    part def OreSat0 :> OreSatSatellite {
        doc /*
            OreSat0 (1U): C3, battery, +Z end card, star tracker, GPS, ACS and DxWiFi cards.
            Provenance: THANK YOU (line 126) (system list of OreSat0).
        */
        attribute :>> sizeU default 1.0 {
            doc /* Source: OreSat0 (line 1): "a 1U CubeSat that provides" */
        }
        attribute :>> orbitAltitude default 525000.0 [m] {
            doc /*
                Deployment altitude. Later status, 2024-08-01: Mission Update (line 185): "We're now down to 370 km" (orbit decaying from 525 km).
                Source: OreSat0 › Flight Heritage, we want it (line 57): "It was launched to a 525 km sun synchronous low earth orbit"
            */
        }
        part c3 : C3Card;
        part batteryCard : BatteryCard;
        part solarModule[4] : SolarModule {
            doc /* Four solar modules, one per 1U face: "That's 4 boards for a 1U" (OreSat bus subsystems, line 67). */
        }
        part endCard : EndCard;
        part endCap[2] : EndCap;
        part starTracker : StarTrackerCard;
        part gps : GpsCard;
        part acs : AcsCard;
        part dxWifi : DxWiFiCard;
        interface c3ToBattery : CanBusLink connect c3.can to batteryCard.can;
        interface c3ToEndCard : CanBusLink connect c3.can to endCard.can;
        interface c3ToStarTracker : CanBusLink connect c3.can to starTracker.can;
        interface c3ToGps : CanBusLink connect c3.can to gps.can;
        interface c3ToAcs : CanBusLink connect c3.can to acs.can;
        interface c3ToDxWiFi : CanBusLink connect c3.can to dxWifi.can;
        interface c3ToEndCardRf : RfLink connect c3.rf to endCard.rf;
    }

    part def OreSat05 :> OreSatSatellite {
        doc /*
            OreSat0.5 (2U): battery, solar, ADCS (reaction wheels, magnetorquers) and CFC demonstration.
            Provenance: Oregon's Second Satellite! (line 49). Its C3 and GPS are not stated, so they are not modelled.
        */
        attribute :>> sizeU default 2.0 {
            doc /* Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude default 510000.0 [m] {
            doc /* Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit" */
        }
        part batteryCard : BatteryCard;
        part solarModule[8] : SolarModule {
            doc /* Eight solar modules: two 1U-face rows of four, from the rule "Each 1U face ... can have a single solar module" (OreSat bus subsystems, line 67). */
        }
        part endCap[2] : EndCap;
        part acs : AcsCard;
        part reactionWheel[4] : ReactionWheel;
        part magnetorquer[3] : Magnetorquer;
        part cfcCard[2] : CfcCard;
        part swirCamera : SwirCamera;
    }

    part def OreSat1 :> OreSatSatellite {
        doc /*
            OreSat1 (2U): C3, battery, +Z end card with helical antenna, DxWiFi, OreSat Live camera and CFC payload.
            Provenance: OreSat bus subsystems (line 67); OreSat Live mission (line 211); Mission 2: CFC (line 1).
        */
        attribute :>> sizeU default 2.0 {
            doc /* Source: Bringing Space to oregon (line 49): "OreSat is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude {
            doc /* Orbit altitude is not stated for OreSat1: its page gives only LEO deployment from the ISS. */
            @TbdMetadata::TBD {
                category = "value";
                reason = "OreSat1 orbit altitude not stated in any source (LEO from the ISS only)";
                resolveBy = "detailed";
            }
        }
        part c3 : C3Card;
        part batteryCard : BatteryCard;
        part solarModule[8] : SolarModule {
            doc /* Eight solar modules: two 1U-face rows of four, from the rule "Each 1U face ... can have a single solar module" (OreSat bus subsystems, line 67). */
        }
        part endCard : EndCard;
        part endCap[2] : EndCap;
        part helicalAntenna : HelicalAntenna;
        part dxWifi : DxWiFiCard;
        part liveCamera : OreSatLiveCamera;
        part cfcCard[2] : CfcCard;
        part swirCamera : SwirCamera;
        interface c3ToBattery : CanBusLink connect c3.can to batteryCard.can;
        interface c3ToEndCard : CanBusLink connect c3.can to endCard.can;
        interface c3ToDxWiFi : CanBusLink connect c3.can to dxWifi.can;
        interface c3ToCfc0 : CanBusLink connect c3.can to cfcCard.can;
        interface c3ToCfc1 : CanBusLink connect c3.can to cfcCard.can;
        interface c3ToEndCardRf : RfLink connect c3.rf to endCard.rf;
    }
}

package OresatBusContext {
    doc /* STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing the three satellites. */
    private import OresatBusTypes::*;
    private import OresatBusSubsystems::*;

    part def OresatBusSystem {
        doc /* Top-level OreSat card-bus product line: OreSat0, OreSat0.5 and OreSat1 built from the shared bus cards. */
        part oresat0 : OreSat0;
        part oresat05 : OreSat05;
        part oresat1 : OreSat1;
        satisfy requirement : OresatBusRequirements::BusScalabilityReq;
        satisfy requirement : OresatBusRequirements::SpecComplianceReq;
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
