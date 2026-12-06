package OresatBusTypes {
    doc /*
        STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem.
        Edit THIS module first, then run `cargo test` before moving to STEP 2.
    */
    private import ScalarValues::*;
    private import SI::*;

    item def PowerSignal {
        doc /* Electrical power carried over the OreSat backplane power domain. */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no backplane power level stated in the sources";
                resolveBy = "detailed";
            }
        }
    }

    item def DataSignal {
        doc /* Data carried over the OreSat CAN bus. */
        attribute 'message' : Real {
            @TbdMetadata::TBD {
                category = "unit";
                reason = "no CAN message unit stated in the sources";
                resolveBy = "detailed";
            }
            @TbdMetadata::TBD {
                category = "value";
                reason = "no CAN message size or rate stated in the sources";
                resolveBy = "detailed";
            }
        }
    }

    item def RfSignal {
        doc /* RF signal carried over the OreSat backplane (UHF, L band, GPS). */
        attribute frequency : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no carrier frequency stated in the sources (UHF downlink and L band uplink named only)";
                resolveBy = "detailed";
            }
        }
    }

    port def PowerPort {
        doc /* Directed power port. */
        out item power : PowerSignal;
    }

    port def DataPort {
        doc /* Directed CAN data port. */
        out item data : DataSignal;
    }

    port def RfPort {
        doc /* Directed RF port. */
        out item rf : RfSignal;
    }

    abstract interface def OresatBusChannel {
        doc /* Abstract parent of the OreSat bus backplane channels. */
    }

    interface def PowerLink :> OresatBusChannel {
        doc /* Backplane power link. */
        end source : PowerPort;
        end sink : ~PowerPort;
    }

    interface def CanDataLink :> OresatBusChannel {
        doc /* Backplane CAN data link. */
        end source : DataPort;
        end sink : ~DataPort;
    }

    interface def RfLink :> OresatBusChannel {
        doc /* Backplane RF link. */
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

    requirement def <'OSB-REQ-001'> ScalableStructureReq {
        doc /* Bus structure scalability limit (1U to 3U), stated in the OreSat bus subsystems page. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 89): \"can be scaled from 1U to 3U\"";
        }
        attribute maxUnits : Real default 3.0 {
            doc /* Source: OreSat bus subsystems (line 89): "can be scaled from 1U to 3U" */
        }
        attribute measuredUnits : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredUnits <= maxUnits }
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

    part def SolarModule {
        doc /* Solar module on one 1U face of the structure. */
        attribute maxPower : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 89): "We get about 2 watts/module in full sun" */
        }
        attribute cellEfficiency : Real default 0.30 {
            doc /* Source: OreSat bus subsystems (line 89): "Each module has two 30% efficient GaAs solar cells" */
        }
        port powerOut : PowerPort;
    }

    part def BatteryCard {
        doc /* Battery card with two independent battery packs. */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 89): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute energy : Real default 133200.0 [J] {
            doc /* Source: OreSat bus subsystems (line 89): "at 5.2 Ah = 37 Wh". Converted: 37 Wh x 3600 s/h = 133200 J. */
        }
        port powerOut : PowerPort;
    }

    part def C3Computer {
        doc /* C3 onboard computer card. */
        port powerIn : ~PowerPort;
        port canBus : DataPort;
        port rfOut : RfPort;
    }

    part def AdcsCard {
        doc /* Attitude control system card. */
        part reactionWheels[4] : ReactionWheel {
            doc /* Source: Attitude Control System (ACS) (line 189): "We use 4 reaction wheels" */
        }
        part magnetorquers[3] : Magnetorquer {
            doc /* Source: Attitude Control System (ACS) (line 189): "using our 3 magnetorquers" */
        }
        port canBus : ~DataPort;
    }

    part def ReactionWheel {
        doc /* Reaction wheel. */
    }

    part def Magnetorquer {
        doc /* Magnetorquer. */
    }

    part def Magnetometer {
        doc /* Magnetometer. */
    }

    part def EndCap {
        doc /* End cap board on the +Z and -Z faces. */
        part magnetometers[2] : Magnetometer {
            doc /* Source: Attitude Determination System (ADS) (line 147): "2x Memsic HMC3883A magnetometers are on each End Cap" */
        }
    }

    part def StarTracker {
        doc /* Star tracker card. */
    }

    part def SdrGpsReceiver {
        doc /* Software-defined radio GPS receiver. */
    }

    part def TurnstileAntenna {
        doc /* Deployable tri-band turnstile antenna. */
        port rf : ~RfPort;
    }

    part def HelicalAntenna {
        doc /* Helical (high gain) antenna on the +Z face. */
        port rf : ~RfPort;
    }

    part def CirrusFluxCamera {
        doc /* Cirrus Flux Camera (short wave infrared). */
    }

    part def OreSatLiveCamera {
        doc /* OreSat Live camera with Schmidt-Cassegrain lens. */
    }

    abstract part def OresatBusPlatform {
        doc /* Shared bus platform: the parts every OreSat unit is built from. */
        attribute formFactorUnits : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        part battery : BatteryCard;
        part c3 : C3Computer;
        part endCaps[2] : EndCap {
            doc /* Source: OreSat bus subsystems (line 89): "fit on the very outer surface of the + Z and - Z sides of the satellite" */
        }
        interface batteryToC3 : PowerLink connect battery.powerOut to c3.powerIn;
    }

    part def OreSat0 :> OresatBusPlatform {
        doc /* OreSat0: 1U CubeSat, flight heritage unit. */
        attribute :>> formFactorUnits default 1.0 {
            doc /* Source: OreSat0 (line 1): "a 1U CubeSat that provides" */
        }
        attribute :>> orbitAltitude default 525000.0 [m] {
            doc /* Source: OreSat0 (line 1): "525 km sun synchronous low earth orbit". Converted: 525 km = 525000 m. */
        }
        part solarModules[4] : SolarModule {
            doc /* Source: OreSat bus subsystems (line 89): "That's 4 boards for a 1U" */
        }
        part starTracker : StarTracker;
        part gps : SdrGpsReceiver;
        part turnstileAntenna : TurnstileAntenna {
            doc /* Source: OreSat bus subsystems (line 89): "These are the turnstile antennas that will be used on the OreSat0" */
        }
    }

    part def OreSat05 :> OresatBusPlatform {
        doc /* OreSat0.5: 2U CubeSat ADCS and CFC technology demonstration. */
        attribute :>> formFactorUnits default 2.0 {
            doc /* Source: Oregon's Second Satellite! (line 49): "OreSat0.5 is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude default 510000.0 [m] {
            doc /* Source: Oregon's Second Satellite! (line 49): "deployed into a 510 km sun synchronous low earth orbit". Converted: 510 km = 510000 m. */
        }
        part adcs : AdcsCard;
        part cfc : CirrusFluxCamera;
    }

    part def OreSat1 :> OresatBusPlatform {
        doc /* OreSat1: 2U CubeSat, original flagship satellite. */
        attribute :>> formFactorUnits default 2.0 {
            doc /* Source: OreSat (line 1): "OreSat is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no altitude stated for OreSat1 in the sources";
                resolveBy = "detailed";
            }
        }
        part helicalAntenna : HelicalAntenna;
        part liveCamera : OreSatLiveCamera;
        part cfc : CirrusFluxCamera;
    }
}

package OresatBusContext {
    doc /*
        STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context composing and wiring
        the subsystems. Finish here, then run `cargo test` + emit + `rsysdsl audit` + `rsysdsl lint`.
    */
    private import OresatBusTypes::*;
    private import OresatBusRequirements::*;
    private import OresatBusSubsystems::*;

    part def OresatBusSystem {
        doc /* Top-level OreSat product line: the three named satellites. */
        part oresat0 : OreSat0;
        part oresat05 : OreSat05;
        part oresat1 : OreSat1;
        satisfy requirement : ScalableStructureReq;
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
