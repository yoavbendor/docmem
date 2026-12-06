package TypeViiUboatTypes {
    doc /* STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    item def ElectricPower {
        doc /* Electrical power delivered from the battery to an electric motor. */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "electrical power per battery-to-motor link is not stated in the Type VII sources";
                resolveBy = "detailed";
            }
        }
    }

    item def AirFlow {
        doc /* Air drawn into the boat through the snorkel head valve. */
        attribute pressure : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "snorkel intake vacuum is described qualitatively only in the sources";
                resolveBy = "detailed";
            }
        }
    }

    item def TorpedoRound {
        doc /* Torpedo load carried through a torpedo tube. */
        attribute diameter : Real default 0.5334 [m] {
            doc /* Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Diameter: 533.4 mm" */
        }
    }

    port def ElectricPowerPort {
        doc /* Electrical power output port (battery to motor). */
        out item power : ElectricPower;
    }

    port def AirPort {
        doc /* Air output port (snorkel head to diesel intake). */
        out item air : AirFlow;
    }

    port def TorpedoPort {
        doc /* Torpedo output port (torpedo to tube). */
        out item torpedo : TorpedoRound;
    }

    abstract interface def TypeViiUboatChannel {
        doc /* Abstract parent of all Type VII channels. */
    }

    interface def ElectricPowerLink :> TypeViiUboatChannel {
        doc /* Battery-to-motor electrical link. */
        end source : ElectricPowerPort;
        end sink : ~ElectricPowerPort;
    }

    interface def AirIntakeLink :> TypeViiUboatChannel {
        doc /* Snorkel-to-diesel air intake link. */
        end source : AirPort;
        end sink : ~AirPort;
    }

    interface def TorpedoLoadLink :> TypeViiUboatChannel {
        doc /* Torpedo-to-tube loading link. */
        end source : TorpedoPort;
        end sink : ~TorpedoPort;
    }
}

package TypeViiUboatRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'REQ-VII-001'> SnorkelSpeedReq {
        @Rationale {
            text = "Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots\"";
        }
        attribute maxSnorkelSpeed : Real default 3.0867 [m/s] {
            doc /* Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots" (converted 6 kn x 0.514444 m/s per kn). Conflict: U-boat › World War II (1939–1945) › U-boat developments › Schnorkel (line 145) gives 8 kn. */
        }
        attribute measuredSnorkelSpeed : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredSnorkelSpeed <= maxSnorkelSpeed }
    }

    requirement def <'REQ-VII-002'> OperatingDepthReq {
        @Rationale {
            text = "Source: German submarine U-47 (1938) › Design (line 11): \"The boat was capable of operating at depths of up to 230 m.\"";
        }
        attribute limitDepth : Real default 230.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "capable of operating at depths of up to 230 m" */
        }
        attribute measuredDepth : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { limitDepth <= measuredDepth }
    }

    requirement def <'REQ-VII-003'> DepthGainReq {
        @Rationale {
            text = "Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): \"diving depth increased by 20%\"";
        }
        attribute limitGain : Real default 0.2 {
            doc /* Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "diving depth increased by 20%" */
        }
        attribute measuredGain : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { limitGain <= measuredGain }
    }
}

package TypeViiUboatSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints and boat instances. */
    private import ScalarValues::*;
    private import TypeViiUboatTypes::*;
    private import SI::*;

    part def PressureHull {
        doc /* Pressure hull (outer hull is the pressure hull on Type VII). */
        attribute maxOperatingDepth : Real default 230.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "capable of operating at depths of up to 230 m" */
        }
        satisfy requirement : TypeViiUboatRequirements::OperatingDepthReq;
    }

    part def Snorkel {
        doc /* Snorkel mast and head valve for diesel running at periscope depth. */
        port airOut : AirPort;
        satisfy requirement : TypeViiUboatRequirements::SnorkelSpeedReq;
    }

    part def DieselEngine {
        doc /* Diesel engine (surface propulsion and battery charging). */
        attribute powerMax : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "per-engine rating is not stated; the 2800 to 3200 PS figure is the boat total (see TypeViiBoat.diesel_total_power)";
                resolveBy = "detailed";
            }
        }
        port airIn : ~AirPort;
    }

    part def ElectricMotor {
        doc /* Electric motor for submerged propulsion. The value is the combined rating of the two motors. */
        attribute totalPower : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "per-motor rating is not stated; the 750 PS figure is the pair total (see TypeViiBoat.motor_total_power)";
                resolveBy = "detailed";
            }
        }
        port powerIn : ~ElectricPowerPort;
    }

    part def Battery {
        doc /* Submarine battery feeding the electric motors. */
        attribute capacity : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "battery capacity is not stated in the Type VII sources";
                resolveBy = "detailed";
            }
        }
        port powerOut : ElectricPowerPort;
    }

    part def TorpedoTube {
        doc /* 53.3 cm bow or stern torpedo tube. */
        attribute bore : Real default 0.533 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "five 53.3 cm torpedo tubes" */
        }
        port torpedoIn : ~TorpedoPort;
    }

    part def G7aTorpedo {
        doc /* G7a(TI) steam torpedo. */
        attribute length : Real default 7.163 [m] {
            doc /* Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "7163 mm" */
        }
        port torpedoOut : TorpedoPort;
    }

    part def G7eTorpedo {
        doc /* G7e electric torpedo (TIIIa variant figures). */
        attribute maxRunDistance : Real default 7500.0 [m] {
            doc /* Source: G7e torpedo › G7e(TIII) (line 21): "The TIIIa had a range of 7500 m" */
        }
    }

    part def DeckGun88 {
        doc /* 8.8 cm SK C/35 deck gun. */
        attribute mass : Real default 776.0 [kg] {
            doc /* Source: 8.8 cm SK C/35 naval gun › Description (line 7): "weighed 776 kg" */
        }
    }

    abstract part def TypeViiBoat {
        doc /* Shared Type VII boat hardware: hull, diesels, motors, battery, snorkel, tubes, torpedoes, deck gun. */
        attribute beam : Real default 6.2 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m" */
        }
        attribute draught : Real default 4.74 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a draught of 4.74 m" */
        }
        attribute dieselTotalPower : Real default 2059397.2 [W] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "producing a total of 2800 to 3200 PS" (lower bound, converted 2800 PS x 735.499 W/PS) */
        }
        attribute motorTotalPower : Real default 551624.25 [W] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS" (converted 750 PS x 735.499 W/PS) */
        }
        attribute length : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        attribute pressureHullLength : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        attribute height : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        attribute surfaceDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        attribute submergedDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        attribute maxSurfaceSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        attribute maxSubmergedSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant";
                resolveBy = "detailed";
            }
        }
        part hull : PressureHull;
        part diesel[2] : DieselEngine;
        part motor[2] : ElectricMotor;
        part battery : Battery;
        part snorkel : Snorkel;
        part tube[5] : TorpedoTube;
        part g7a : G7aTorpedo;
        part g7e : G7eTorpedo;
        part deckGun : DeckGun88;
        interface batteryToMotor : ElectricPowerLink connect battery.powerOut to motor.powerIn;
        interface snorkelToDiesel : AirIntakeLink connect snorkel.airOut to diesel.airIn;
        interface g7aToTube : TorpedoLoadLink connect g7a.torpedoOut to tube.torpedoIn;
    }

    abstract part def TypeViiB :> TypeViiBoat {
        doc /* Type VIIB class: saddle tanks carry fuel, and the hull is longer than the VIIA. */
        attribute saddleTankFuel : Real default 40000.0 [kg] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIB (line 39): "saddle tanks with 40 t of fuel" */
        }
    }

    abstract part def TypeViiC :> TypeViiBoat {
        doc /* Type VIIC class: standard 18.5 mm pressure-hull plate (the VIIC/41 variant raised it to 21 mm for +20% diving depth). */
        attribute hullPlateThickness : Real default 0.0185 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "By increasing the thickness of the hull from 18.5 mm to 21 mm" */
        }
        satisfy requirement : TypeViiUboatRequirements::DepthGainReq;
    }

    part def U47 :> TypeViiB {
        doc /*
            U-47, a Type VIIB boat (Germaniawerft yard no. 582, commissioned 17 Dec 1938 under Günther Prien).
            Service record: sank 31 enemy vessels and disappeared in March 1941. Source: German submarine U-47 (1938) (line 3): "she sank a total of 31 enemy vessels".
            Provenance: German submarine U-47 (1938) › Design (line 11); › Service history › First patrol (line 21).
        */
        attribute :>> length default 66.5 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a total length of 66.50 m" */
        }
        attribute :>> pressureHullLength default 48.8 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a pressure hull length of 48.80 m" */
        }
        attribute :>> height default 9.5 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a height of 9.50 m" */
        }
        attribute :>> surfaceDisplacement default 753000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "displacement of 753 t when at the surface" (converted t to kg) */
        }
        attribute :>> submergedDisplacement default 857000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "857 t while submerged" (converted t to kg) */
        }
        attribute :>> maxSurfaceSpeed default 9.2086 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "maximum surface speed of 17.9 kn" (converted 17.9 kn x 0.514444 m/s per kn) */
        }
        attribute :>> maxSubmergedSpeed default 4.1156 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (converted 8 kn x 0.514444 m/s per kn) */
        }
    }

    part def U96 :> TypeViiC {
        doc /*
            U-96, a Type VIIC boat (Germaniawerft yard no. 601, commissioned 14 Sep 1940 under Lehmann-Willenbrock).
            Provenance: German submarine U-96 (1940) › Design (line 9); › Service history.
        */
        attribute :>> length default 67.1 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a total length of 67.10 m" */
        }
        attribute :>> pressureHullLength default 50.5 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m" */
        }
        attribute :>> height default 9.6 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a height of 9.60 m" */
        }
        attribute :>> surfaceDisplacement default 769000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "displacement of 769 t when at the surface" (converted t to kg) */
        }
        attribute :>> submergedDisplacement default 871000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged" (converted t to kg) */
        }
        attribute :>> maxSurfaceSpeed default 9.1057 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "maximum surface speed of 17.7 kn" (converted 17.7 kn x 0.514444 m/s per kn) */
        }
        attribute :>> maxSubmergedSpeed default 3.9098 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (converted 7.6 kn x 0.514444 m/s per kn) */
        }
    }
}

package TypeViiUboatContext {
    doc /* STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boats. */
    private import TypeViiUboatTypes::*;
    private import TypeViiUboatSubsystems::*;

    part def TypeViiUboatSystem {
        doc /* Top-level Type VII context: the two modelled boat instances. */
        part u47 : U47;
        part u96 : U96;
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
