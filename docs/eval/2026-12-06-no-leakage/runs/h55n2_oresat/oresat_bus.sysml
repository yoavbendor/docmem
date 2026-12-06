package OresatBusTypes {
    doc /* Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every OreSat satellite. */
    private import ScalarValues::*;
    private import SI::*;

    item def CanFrame {
        doc /* Frame carried on the CAN bus between cards (over the backplane). */
        attribute bitRate : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CAN bit rate is not stated in any source page read so far";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* RF signal carried between a C3 radio and an antenna. */
        attribute frequency : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "carrier frequency is stated per antenna, see TurnstileAntenna";
                resolveBy = "detailed";
            }
        }
    }

    port def CanPort {
        doc /* Directed CAN port (connect to `Conjugated<CanPort>`). */
        out item 'frame' : CanFrame;
    }

    port def RfPort {
        doc /* Directed RF port (connect to `Conjugated<RfPort>`). */
        out item signal : RfSignal;
    }

    interface def CanBusLink {
        doc /* CAN bus link between cards (modeled point to point; the bus itself is multi-drop). */
        end source : CanPort;
        end sink : ~CanPort;
    }

    interface def RfLink {
        doc /* RF link between a C3 radio and an antenna. */
        end source : RfPort;
        end sink : ~RfPort;
    }
}

package OresatBusRequirements {
    doc /* Layer 2 (`OresatBusRequirements`): requirements stated in the OreSat sources. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'OSAT-REQ-001'> CubeSatStructureReq {
        doc /* CubeSat structure compliance. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"OreSat structure is compliant to the\" CubeSat Developer's Specification \"v13 and later.\"";
        }
        attribute minSpecVersion : Real default 13.0 {
            doc /* Source: OreSat bus subsystems (line 67): "OreSat structure is compliant to the" ... "v13 and later" */
        }
        attribute actualSpecVersion : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { actualSpecVersion >= minSpecVersion }
    }

    requirement def <'OSAT-REQ-002'> SolarModuleLimitReq {
        doc /* Solar module count per 1U face. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"Each 1U face of the OreSat structure can have a single solar module. That's 4 boards for a 1U\"";
        }
        attribute maxSolarModules : Real default 4.0 {
            doc /* Source: OreSat bus subsystems (line 67): "That's 4 boards for a 1U, and up to 12 for a 3U." */
        }
        attribute actualSolarModules : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { actualSolarModules <= maxSolarModules }
    }

    requirement def <'OSAT-REQ-003'> BatteryCapacityReq {
        doc /* Battery card capacity (stated per card, two packs). */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"at 5.2 Ah = 37 Wh\"";
        }
        attribute minCardCapacity : Real default 5.2 [A*h] {
            doc /* Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh" */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "amp-hour: battery capacity as stated by the source";
                resolveBy = "detailed";
            }
        }
        attribute actualCardCapacity : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "amp-hour: battery capacity as stated by the source";
                resolveBy = "detailed";
            }
        }
        require constraint { actualCardCapacity >= minCardCapacity }
    }
}

package OresatBusSubsystems {
    doc /* Layer 3 (`OresatBusSubsystems`): one part definition per card, antenna, frame and sensor. */
    private import OresatBusTypes::*;
    private import OresatBusRequirements::*;
    private import ScalarValues::*;
    private import SI::*;

    part def C3Computer {
        doc /* C3 onboard computer card: CAN master, UHF transceiver (STM32F439 per OreSat0 page). */
        port can : CanPort;
        port uhfRadio : RfPort;
    }

    part def BatteryPack {
        doc /* One 2S1P battery pack of 18650 Li-ion cells. */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: THANK YOU (line 126): "2x 2S1P packs of 18650 Li Ion cells (2x 7.2Vnom @ 2.6 Ah = 38 Wh of storage)" */
        }
        attribute capacity : Real default 2.6 [A*h] {
            doc /* Source: THANK YOU (line 126): "2x 7.2Vnom @ 2.6 Ah = 38 Wh of storage" (2.6 Ah per pack; the card's 5.2 Ah total is the sum of its two packs) */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "amp-hour: battery capacity as stated by the source";
                resolveBy = "detailed";
            }
        }
    }

    part def BatteryCard {
        doc /* Battery card: two independent battery packs, fuel gauging, inhibit and disconnect switches. */
        part pack[2] : BatteryPack {
            doc /* Source: OreSat bus subsystems (line 67): "Each battery card has two independent battery packs on it." */
        }
        port can : ~CanPort;
        satisfy requirement : BatteryCapacityReq;
    }

    part def SolarModule {
        doc /* Solar module: two GaAs cells with an on-board MPPT. */
        attribute sunPower : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun." */
        }
    }

    part def TurnstileAntenna {
        doc /* Deployable tri-band turnstile antenna. */
        attribute uhfFrequency : Real default 436500000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "Deployable tri-band turnstile antenna (UHF @ 436.5 MHz / L band @ 1.265 GHz / L1 band @ 1.575 GHz)" (436.5 MHz converted to Hz) */
        }
        attribute lBandFrequency : Real default 1265000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "L band @ 1.265 GHz" (1.265 GHz converted to Hz) */
        }
        attribute l1Frequency : Real default 1575000000.0 [Hz] {
            doc /* Source: THANK YOU (line 126): "L1 band @ 1.575 GHz" (1.575 GHz converted to Hz) */
        }
    }

    part def EndCard {
        doc /* End card (top or bottom card slot): holds the deployable antenna. */
        part antenna : TurnstileAntenna;
        port can : ~CanPort;
        port rfIn : ~RfPort;
    }

    part def Magnetometer {
        doc /* Magnetometer (HMC3883A). */
    }

    part def EndCap {
        doc /* End cap on the +Z or -Z face, carrying two magnetometers. */
        part magnetometer[2] : Magnetometer {
            doc /* Source: THANK YOU (line 126): "2x HMC3883A magnetometers." */
        }
    }

    part def StarTrackerCard {
        doc /* Star tracker card (ON Semi AR0134 camera, Linux processor). */
        port can : ~CanPort;
    }

    part def AcsCard {
        doc /* ADCS card: IMU and magnetometer interface. */
        port can : ~CanPort;
    }

    part def ReactionWheel {
        doc /* Reaction wheel. */
    }

    part def Magnetorquer {
        doc /* Magnetorquer coil. */
    }

    part def SdrGpsCard {
        doc /* SDR GPS card (MAX2771 raw-IQ receiver, SkyTraq Venus 0838). */
        port can : ~CanPort;
    }

    part def DxWifiCard {
        doc /* DxWiFi card (long-distance WiFi, Atheros AR9271 radio, S band PA). */
        port can : ~CanPort;
    }

    part def CfcSensor {
        doc /* Cirrus Flux Camera SWIR sensor. */
    }

    part def CfcProcessorCard {
        doc /* CFC card that controls the camera and cooler. */
        port can : ~CanPort;
    }

    part def HelicalAntenna {
        doc /* High-gain helical antenna on the +Z face. */
    }

    part def OreSatLiveCamera {
        doc /* OreSat Live camera payload with Schmidt-Cassegrain lens. */
    }

    abstract part def OresatFrame {
        doc /* Aluminum card-cage frame (abstract: size set by each variant). */
        attribute structureUnits : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "abstract base: each variant sets its own U size";
                resolveBy = "detailed";
            }
        }
    }

    part def Frame1U :> OresatFrame {
        doc /* 1U frame (6061 aluminum, anodized black). */
        attribute :>> structureUnits default 1.0 {
            doc /* Source: OreSat0 › Flight Heritage, we want it (line 57): "a 1U CubeSat that provides" */
        }
        satisfy requirement : CubeSatStructureReq;
    }

    part def Frame2U :> OresatFrame {
        doc /* 2U frame. */
        attribute :>> structureUnits default 2.0 {
            doc /* Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat" */
        }
        satisfy requirement : CubeSatStructureReq;
    }

    abstract part def OresatSatellite {
        doc /* Common class of the OreSat product line: each satellite states its own orbit altitude. */
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "abstract class: each variant states its own orbit altitude";
                resolveBy = "detailed";
            }
        }
    }

    part def Oresat0 :> OresatSatellite {
        doc /* OreSat0 (1U): flight-heritage satellite. */
        attribute :>> orbitAltitude default 525000.0 [m] {
            doc /* Source: OreSat0 › Flight Heritage, we want it (line 57): "launched to a 525 km sun synchronous low earth orbit" (525 km converted to m) */
        }
        attribute decayedOrbitAltitude : Real default 370000.0 [m] {
            doc /* Source: 2024-08-01: Mission Update (line 185): "We're now down to 370 km" (370 km converted to m) */
        }
        part 'frame' : Frame1U;
        part c3 : C3Computer;
        part battery : BatteryCard;
        part solar[4] : SolarModule {
            doc /* Source: THANK YOU (line 126): "4x solar modules (v5.3)" */
        }
        part endCard : EndCard;
        part endCap[2] : EndCap {
            doc /* Source: THANK YOU (line 126): "+Z End Cap (v1.1)" and "-Z End Cap (v1.2)" */
        }
        part starTracker : StarTrackerCard;
        part acs : AcsCard;
        part gps : SdrGpsCard;
        part dxwifi : DxWifiCard;
        interface c3ToBattery : CanBusLink connect c3.can to battery.can;
        interface c3ToEndCard : CanBusLink connect c3.can to endCard.can;
        interface c3ToStarTracker : CanBusLink connect c3.can to starTracker.can;
        interface c3ToAcs : CanBusLink connect c3.can to acs.can;
        interface c3ToGps : CanBusLink connect c3.can to gps.can;
        interface c3ToDxWifi : CanBusLink connect c3.can to dxwifi.can;
        interface c3UhfToEndCardAntenna : RfLink connect c3.uhfRadio to endCard.rfIn;
        satisfy requirement : SolarModuleLimitReq;
    }

    part def Oresat05 :> OresatSatellite {
        doc /*
            OreSat0.5 (2U): ADCS and CFC technology demonstration. The C3 and battery are the common
            OreSat bus cards; the sources do not itemize the 0.5 card list beyond ADCS and CFC.
        */
        attribute :>> orbitAltitude default 510000.0 [m] {
            doc /* Source: Oregon's Second Satellite! (line 49): "it was deployed into a 510 km sun synchronous low earth orbit" (510 km converted to m) */
        }
        part 'frame' : Frame2U;
        part c3 : C3Computer;
        part battery : BatteryCard {
            doc /* Source: 2024-12-23: Update (line 87): "We noticed that our batteries were very slowly discharging" (qualitative only; no value given) */
        }
        part acs : AcsCard;
        part reactionWheel[4] : ReactionWheel {
            doc /* Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels" (OreSat bus ADCS; per-satellite fit inferred from the 0.5 ADCS demo) */
        }
        part magnetorquer[3] : Magnetorquer {
            doc /* Source: Attitude Control System (ACS) (line 189): "using our 3 magnetorquers" */
        }
        part cfcSensor : CfcSensor;
        part cfcProcessor[2] : CfcProcessorCard {
            doc /* Source: Cirrus Flux Cam mission (line 247): "These two card controls the CFC camera and cooler." */
        }
        interface c3ToBattery : CanBusLink connect c3.can to battery.can;
        interface c3ToAcs : CanBusLink connect c3.can to acs.can;
        interface c3ToCfcProcessor0 : CanBusLink connect c3.can to cfcProcessor.can;
        interface c3ToCfcProcessor1 : CanBusLink connect c3.can to cfcProcessor.can;
    }

    part def Oresat1 :> OresatSatellite {
        doc /*
            OreSat1 (2U, called 'OreSat' on its page): OreSat Live and CFC missions. The C3 and battery
            are the common OreSat bus cards; the orbit altitude is not stated for this satellite.
        */
        attribute :>> orbitAltitude {
            @TbdMetadata::TBD {
                category = "value";
                reason = "orbit altitude not stated for OreSat1 in the sources (the 400 km figure is a mission nickname)";
                resolveBy = "detailed";
            }
        }
        part 'frame' : Frame2U;
        part c3 : C3Computer;
        part battery : BatteryCard;
        part dxwifi : DxWifiCard {
            doc /* Source: Mission 1: OreSat Live (line 1): "DxWiFi is our long distance WiFi project." */
        }
        part helicalAntenna : HelicalAntenna {
            doc /* Source: OreSat Live mission (line 211): "The helical or high gain antenna is the spiral, single-pronged antenna on the +Z face" */
        }
        part liveCamera : OreSatLiveCamera;
        part cfcSensor : CfcSensor;
        part cfcProcessor[2] : CfcProcessorCard {
            doc /* Source: Cirrus Flux Cam mission (line 247): "These two card controls the CFC camera and cooler." */
        }
        interface c3ToBattery : CanBusLink connect c3.can to battery.can;
        interface c3ToDxWifi : CanBusLink connect c3.can to dxwifi.can;
        interface c3ToCfcProcessor0 : CanBusLink connect c3.can to cfcProcessor.can;
        interface c3ToCfcProcessor1 : CanBusLink connect c3.can to cfcProcessor.can;
    }
}

package OresatBusContext {
    doc /* Layer 4 (`OresatBusContext`): the single top-level context composing the OreSat product line. */
    private import OresatBusTypes::*;
    private import OresatBusSubsystems::*;

    part def OresatProductLine {
        doc /* Top-level OreSat product line: one modular card bus, three satellites. */
        part oresat0 : Oresat0;
        part oresat05 : Oresat05;
        part oresat1 : Oresat1;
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
