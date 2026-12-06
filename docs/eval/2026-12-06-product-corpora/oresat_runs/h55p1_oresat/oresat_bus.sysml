package OresatBusTypes {
    doc /*
        STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
        Edit THIS module first, then run `cargo test` before moving to STEP 2.
    */
    private import ScalarValues::*;
    private import SI::*;

    item def CanMessage {
        doc /* One CAN bus message between OreSat cards. */
        attribute period : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CAN message period not stated in any passage read";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* One radio link signal (UHF downlink, L band, GPS L1, S band). */
        attribute carrier : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "generic signal: each link's carrier is set on its antenna or card, not here";
                resolveBy = "detailed";
            }
        }
    }

    port def CanPort {
        doc /* CAN bus port (directed output; cards receive through Conjugated<CanPort>). */
        out item 'message' : CanMessage;
    }

    port def RfPort {
        doc /* Radio port (directed output; antennas receive through Conjugated<RfPort>). */
        out item signal : RfSignal;
    }

    interface def CanBusLink {
        doc /* CAN bus link between two cards. */
        end source : CanPort;
        end sink : ~CanPort;
    }

    interface def RfLink {
        doc /* Radio link from the C3 transceiver to an antenna. */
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

    requirement def <'OR-REQ-001'> StructureComplianceReq {
        doc /* The OreSat structure shall comply with the CubeSat Developer's Specification (v13 and later). */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"v13 and later\" (structure is compliant to the CubeSat Developer's Specification)";
        }
        attribute requiredSpecVersion : Real default 13.0 {
            doc /* Source: OreSat bus subsystems (line 67): "v13 and later" */
        }
        attribute measuredSpecVersion : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { requiredSpecVersion <= measuredSpecVersion }
    }
}

package OresatBusSubsystems {
    doc /*
        STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable subsystem blueprints (`part def`),
        typed by layer-1 ports and satisfying layer-2 requirements. Run `cargo test` before STEP 4.
    */
    private import OresatBusTypes::*;
    private import OresatBusRequirements::*;
    private import ScalarValues::*;
    private import SI::*;

    part def OreSatFrame {
        doc /*
            Shared 1U/2U/3U aluminum frame (card-cage structure).
            Provenance: OreSat bus subsystems (line 67)
        */
        satisfy requirement : StructureComplianceReq;
    }

    part def SolarModule {
        doc /*
            Solar module on one structure face (shared design, v5.3).
            Provenance: OreSat bus subsystems (line 67)
        */
        attribute fullSunPower : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun." */
        }
        attribute cellEfficiency : Real default 0.30 {
            doc /* Source: OreSat bus subsystems (line 67): "Each module has two 30% efficient GaAs solar cells" */
        }
    }

    part def BatteryCard {
        doc /*
            Battery card (shared design, v3).
            Provenance: OreSat bus subsystems (line 67)
        */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute energy : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "sources conflict: 37 Wh (OreSat bus subsystems, line 67) vs 38 Wh (THANK YOU, line 126)";
                resolveBy = "detailed";
            }
        }
        port can : ~CanPort;
    }

    part def C3Card {
        doc /*
            C3 onboard computer card (shared design, v5).
            Provenance: OreSat bus subsystems (line 67)
        */
        port can : CanPort;
        port uhfRadio : RfPort;
    }

    part def TurnstileAntenna {
        doc /*
            Deployable tri-band turnstile antenna. The frequencies are stated for the OreSat0
            turnstile only (THANK YOU, line 99); no other satellite's antenna frequencies are stated.
            Provenance: THANK YOU (line 99)
        */
        attribute uhfFrequency : Real default 436.5e6 [Hz] {
            doc /* Source: THANK YOU (line 99): "UHF @ 436.5 MHz" */
        }
        attribute lBandFrequency : Real default 1.265e9 [Hz] {
            doc /* Source: THANK YOU (line 99): "L band @ 1.265 GHz" */
        }
        attribute l1Frequency : Real default 1.575e9 [Hz] {
            doc /* Source: THANK YOU (line 99): "L1 band @ 1.575 GHz" */
        }
        port rf : ~RfPort;
    }

    part def EndCard {
        doc /*
            End card carrying the deployable antenna (+Z).
            Provenance: THANK YOU (line 99)
        */
        part antenna : TurnstileAntenna;
    }

    part def Magnetometer {
        doc /*
            Magnetometer (Memsic HMC3883A).
            Provenance: Attitude Determination System (ADS) (line 147)
        */
    }

    part def EndCap {
        doc /*
            End cap board on the +Z or -Z face, with two magnetometers.
            Provenance: Attitude Determination System (ADS) (line 147)
        */
        part magnetometer[2] : Magnetometer {
            doc /* Source: Attitude Determination System (ADS) (line 147): "2x Memsic HMC3883A magnetometers are on each End Cap" */
        }
    }

    part def StarTrackerCard {
        doc /*
            Star tracker card (ON Semi AR0134 camera).
            Provenance: Attitude Determination System (ADS) (line 147)
        */
    }

    part def GpsCard {
        doc /*
            SDR GPS receiver card.
            Provenance: THANK YOU (line 99)
        */
    }

    part def AcsCard {
        doc /*
            ACS card: 6 DOF IMU and magnetometer circuitry.
            Provenance: THANK YOU (line 126)
        */
        attribute imuDof : Real default 6.0 {
            doc /* Source: THANK YOU (line 126): "6 DOF IMU and circuitry to communicate with magnetometers" */
        }
        port can : ~CanPort;
    }

    part def ReactionWheel {
        doc /*
            Reaction wheel with its custom motor driver board.
            Provenance: Attitude Control System (ACS) (line 189)
        */
        attribute torque : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "wheel torque not stated in sources";
                resolveBy = "detailed";
            }
        }
    }

    part def Magnetorquer {
        doc /*
            Magnetorquer used to push against Earth's magnetic field.
            Provenance: Attitude Control System (ACS) (line 189)
        */
    }

    part def DxWiFiCard {
        doc /*
            DxWiFi long-distance WiFi experiment card (Octavo + Atheros AR9271 + S band PA).
            Provenance: THANK YOU (line 126)
        */
        attribute carrierFrequency : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "S band carrier frequency not stated in sources";
                resolveBy = "detailed";
            }
        }
    }

    part def CfcProcessorCard {
        doc /*
            CFC processor card: controls the CFC camera and cooler.
            Provenance: Cirrus Flux Cam mission (line 247)
        */
        port can : ~CanPort;
    }

    part def CfcSensorCard {
        doc /*
            CFC sensor card: short wave infrared (SWIR) camera.
            Provenance: Cirrus Flux Cam mission (line 247)
        */
    }

    part def HelicalAntenna {
        doc /*
            High-gain helical antenna on the +Z face.
            Provenance: OreSat Live mission (line 211)
        */
        port rf : ~RfPort;
    }

    part def OreSatLiveCamera {
        doc /*
            OreSat Live camera and lens (mission 1 payload).
            Provenance: OreSat Live mission (line 211)
        */
    }

    abstract part def OreSatSpacecraft {
        doc /*
            Shared bus of every OreSat satellite: frame, C3, battery, end card and end caps.
            Provenance: The OreSat Bus (line 61)
        */
        attribute sizeU : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "size set per satellite by subclasses";
                resolveBy = "detailed";
            }
        }
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "orbit set per satellite by subclasses";
                resolveBy = "detailed";
            }
        }
        part 'frame' : OreSatFrame;
        part c3 : C3Card;
        part battery : BatteryCard;
        part endCard : EndCard;
        part endCap[2] : EndCap;
        interface c3ToBattery : CanBusLink connect c3.can to battery.can;
        interface c3ToTurnstile : RfLink connect c3.uhfRadio to endCard.antenna.rf;
    }

    part def OreSat0Spacecraft :> OreSatSpacecraft {
        doc /*
            OreSat0: 1U satellite.
            Provenance: OreSat0 (line 1)
        */
        attribute :>> sizeU default 1.0 {
            doc /* Source: OreSat0 (line 1): "a 1U CubeSat that provides" */
        }
        attribute :>> orbitAltitude default 525000.0 [m] {
            doc /* Source: OreSat0 (line 1): "525 km sun synchronous low earth orbit" */
        }
        part solarModule[4] : SolarModule {
            doc /* Source: OreSat bus subsystems (line 67): "That's 4 boards for a 1U" */
        }
        part acs : AcsCard;
        part starTracker : StarTrackerCard;
        part gps : GpsCard;
        part dxwifi : DxWiFiCard;
    }

    part def OreSat05Spacecraft :> OreSatSpacecraft {
        doc /*
            OreSat0.5: 2U ADCS and CFC technology demonstrator.
            Provenance: OreSat0.5 (line 1)
        */
        attribute :>> sizeU default 2.0 {
            doc /* Source: OreSat0.5 (line 1): "OreSat0.5 is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude default 510000.0 [m] {
            doc /* Source: OreSat0.5 (line 1): "510 km sun synchronous low earth orbit" */
        }
        part solarModule[8] : SolarModule {
            doc /* Source: OreSat bus subsystems (line 67): "Each 1U face of the OreSat structure can have a single solar module." (2U = 2 modules per face on 4 faces = 8; derived from this rule) */
        }
        part reactionWheel[4] : ReactionWheel {
            doc /* Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels to precisely control which way OreSat is pointed." */
        }
        part magnetorquer[3] : Magnetorquer {
            doc /* Source: Attitude Control System (ACS) (line 189): "using our 3 magnetorquers" */
        }
        part acs : AcsCard;
        part cfcProcessor : CfcProcessorCard;
        part cfcSensor : CfcSensorCard;
    }

    part def OreSat1Spacecraft :> OreSatSpacecraft {
        doc /*
            OreSat1: 2U flagship satellite with two missions (OreSat Live and CFC).
            Provenance: OreSat (line 1)
        */
        attribute :>> sizeU default 2.0 {
            doc /* Source: OreSat (line 1): "OreSat is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude {
            @TbdMetadata::TBD {
                category = "value";
                reason = "OreSat1 orbit altitude not stated in sources";
                resolveBy = "detailed";
            }
        }
        part solarModule[8] : SolarModule {
            doc /* Source: OreSat bus subsystems (line 67): "Each 1U face of the OreSat structure can have a single solar module." (2U = 2 modules per face on 4 faces = 8; derived from this rule) */
        }
        part helicalAntenna : HelicalAntenna;
        part liveCamera : OreSatLiveCamera;
        part cfcProcessor : CfcProcessorCard;
        part cfcSensor : CfcSensorCard;
    }
}

package OresatBusContext {
    doc /*
        STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing and wiring
        the subsystems. Finish here, then run `cargo test` + emit + `rsysdsl audit` + `rsysdsl lint`.
    */
    private import OresatBusTypes::*;
    private import OresatBusSubsystems::*;

    part def OresatBusSystem {
        doc /* OreSat product line: the three satellites built from the shared OreSat card bus. */
        part oresat0 : OreSat0Spacecraft;
        part oresat05 : OreSat05Spacecraft;
        part oresat1 : OreSat1Spacecraft;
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
