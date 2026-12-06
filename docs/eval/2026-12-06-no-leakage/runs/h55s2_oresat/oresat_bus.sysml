package OresatBusTypes {
    doc /* STEP 1 of 4 — Layer 1 (`OresatBusTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    abstract interface def OresatBusChannel {
        doc /* Abstract parent of the OreSat bus channels. */
    }

    item def PowerFlow {
        doc /* Power transferred over the OreSat power domain. */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no power-domain rating stated in the sources";
                resolveBy = "detailed";
            }
        }
    }

    item def CanBusSignal {
        doc /* CAN bus traffic carried between the C3 computer and the cards. */
        attribute bitRate : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CAN bit rate not stated in the sources";
                resolveBy = "detailed";
            }
        }
    }

    port def PowerPort {
        doc /* Power output port (connect to `Conjugated<PowerPort>`). */
        out item 'flow' : PowerFlow;
    }

    port def CanPort {
        doc /* CAN bus port (connect to `Conjugated<CanPort>`). */
        out item 'frame' : CanBusSignal;
    }

    interface def PowerLink :> OresatBusChannel {
        doc /* Power link between a source card and a consuming card. */
        end source : PowerPort;
        end sink : ~PowerPort;
    }

    interface def CanBusLink :> OresatBusChannel {
        doc /* CAN bus link between the C3 computer and a card. */
        end source : CanPort;
        end sink : ~CanPort;
    }
}

package OresatBusRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`OresatBusRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'OSB-REQ-001'> StructureScalingReq {
        doc /* Structure scaling limit from the OreSat bus description. */
        @Rationale {
            text = "Source: OreSat bus subsystems (line 67): \"can be scaled from 1U to 3U\"";
        }
        attribute maxStructureUnits : Real default 3.0 {
            doc /* Source: OreSat bus subsystems (line 67): "can be scaled from 1U to 3U" */
        }
        attribute measuredStructureUnits : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredStructureUnits <= maxStructureUnits }
    }
}

package OresatBusSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`OresatBusSubsystems`): reusable subsystem blueprints and satellite variants. */
    private import ScalarValues::*;
    private import OresatBusTypes::*;
    private import SI::*;

    part def BatteryPack {
        doc /* Battery pack: cells in series. */
        attribute cellsInSeries : Real default 2.0 {
            doc /* Source: OreSat bus subsystems (line 67): "Each pack is 2 Lithium Ion 18650 cells in series" */
        }
        attribute packCapacity : Real default 9360.0 [A*s] {
            doc /* Source: THANK YOU (line 154): "2x 2S1P packs of 18650 Li Ion cells (2x 7.2Vnom @ 2.6 Ah = 38 Wh of storage)" (2.6 Ah = 9360 A*s) */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "2.6 Ah stated in source, converted to A*s (not a listed SI unit)";
                resolveBy = "detailed";
            }
        }
    }

    part def BatteryCard {
        doc /* Battery card with two independent packs. */
        attribute nominalVoltage : Real default 7.2 [V] {
            doc /* Source: OreSat bus subsystems (line 67): "a card gives us a capacity of 7.2 V (nominal)" */
        }
        attribute capacity : Real default 18720.0 [A*s] {
            doc /* Source: OreSat bus subsystems (line 67): "at 5.2 Ah = 37 Wh" (5.2 Ah x 3600 s/h = 18720 A*s) */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "5.2 Ah stated in source, converted to A*s (not a listed SI unit)";
                resolveBy = "detailed";
            }
        }
        part pack[2] : BatteryPack;
        port powerOut : PowerPort;
    }

    part def C3Card {
        doc /* C3 onboard computer card. */
        attribute emmcCapacity : Real default 16000000000.0 [CustomUnitMetadata::B] {
            doc /* Source: OreSat bus subsystems (line 67): "ARM Cortex M4 on board computer, 16 GB eMMC memory" (16 GB = 16000000000 B) */
            @TbdMetadata::TBD {
                category = "custom_unit";
                reason = "storage stated in GB; SI byte used (not a listed SI unit)";
                resolveBy = "detailed";
            }
        }
        port powerIn : ~PowerPort;
        port canOut : CanPort;
    }

    part def ReactionWheel {
        doc /* Reaction wheel (one of four). */
    }

    part def Magnetorquer {
        doc /* Magnetorquer (one of three). */
    }

    part def AcsCard {
        doc /* Attitude control card. */
        part reactionWheel[4] : ReactionWheel;
        part magnetorquer[3] : Magnetorquer;
        port canIn : ~CanPort;
    }

    part def Magnetometer {
        doc /* Magnetometer on an end cap. */
    }

    part def EndCap {
        doc /* End cap board on the +Z / -Z faces. */
        part magnetometer[2] : Magnetometer;
    }

    part def SolarModule {
        doc /* Solar module on one structure face. */
        attribute powerPerModule : Real default 2.0 [W] {
            doc /* Source: OreSat bus subsystems (line 67): "We get about 2 watts/module in full sun." */
        }
        attribute cellEfficiency : Real default 0.30 {
            doc /* Source: OreSat bus subsystems (line 67): "Each module has two 30% efficient GaAs solar cells" */
        }
    }

    abstract part def OresatSatellite {
        doc /* Abstract OreSat satellite: shared bus structure of every variant. */
        attribute structureUnits : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model";
                resolveBy = "detailed";
            }
        }
        attribute orbitAltitude : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model";
                resolveBy = "detailed";
            }
        }
    }

    part def OreSat0 :> OresatSatellite {
        doc /* OreSat0: 1U flight-heritage satellite. */
        attribute :>> structureUnits default 1.0 {
            doc /* Source: OreSat0 (line 1): "a 1U CubeSat" */
        }
        attribute :>> orbitAltitude default 525000.0 [m] {
            doc /* Source: OreSat0 (line 1): "a 525 km sun synchronous low earth orbit" (525 km = 525000 m) */
        }
        part battery : BatteryCard;
        part c3 : C3Card;
        part solar[4] : SolarModule {
            doc /* Source: OreSat bus subsystems (line 67): "That's 4 boards for a 1U" */
        }
        interface batteryToC3 : PowerLink connect battery.powerOut to c3.powerIn;
        satisfy requirement : OresatBusRequirements::StructureScalingReq;
    }

    part def OreSat05 :> OresatSatellite {
        doc /* OreSat0.5: 2U technology-demonstration satellite. */
        attribute :>> structureUnits default 2.0 {
            doc /* Source: OreSat0.5 (line 1): "OreSat0.5 is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude default 510000.0 [m] {
            doc /* Source: OreSat0.5 (line 1): "deployed into a 510 km sun synchronous low earth orbit" (510 km = 510000 m) */
        }
        part battery : BatteryCard;
        part c3 : C3Card;
        part acs : AcsCard;
        interface batteryToC3 : PowerLink connect battery.powerOut to c3.powerIn;
        interface c3ToAcs : CanBusLink connect c3.canOut to acs.canIn;
    }

    part def OreSat1 :> OresatSatellite {
        doc /* OreSat1: 2U flagship satellite. */
        attribute :>> structureUnits default 2.0 {
            doc /* Source: OreSat (line 1): "OreSat is a 2U CubeSat" */
        }
        attribute :>> orbitAltitude {
            @TbdMetadata::TBD {
                category = "value";
                reason = "OreSat1 orbit altitude not stated in the sources (only 'low earth orbit')";
                resolveBy = "detailed";
            }
        }
        part battery : BatteryCard;
        part c3 : C3Card;
        part acs : AcsCard;
        part endcap[2] : EndCap;
        interface batteryToC3 : PowerLink connect battery.powerOut to c3.powerIn;
        interface c3ToAcs : CanBusLink connect c3.canOut to acs.canIn;
    }
}

package OresatBusContext {
    doc /* STEP 4 of 4 — Layer 4 (`OresatBusContext`): the single top-level context. */
    private import OresatBusTypes::*;
    private import OresatBusSubsystems::*;

    part def OresatBusSystem {
        doc /* Top-level OreSat product line context: the three satellite variants. */
        part oresat0 : OreSat0;
        part oresat05 : OreSat05;
        part oresat1 : OreSat1;
        satisfy requirement : OresatBusRequirements::StructureScalingReq;
    }
}

library package CustomUnitMetadata {
    doc /* Auto-generated declarations for custom units referenced by `custom_unit` TBDs so models pass strict OMG stdlib validation while tracking each non-SI unit in the TBD ledger. */
    private import MeasurementReferences::*;

    attribute B : MeasurementUnit;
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
