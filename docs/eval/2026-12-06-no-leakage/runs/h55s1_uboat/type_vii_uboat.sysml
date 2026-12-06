package TypeViiUboatTypes {
    doc /* STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    item def ShaftPower {
        doc /* Shaft (propulsion) power delivered by a drive unit to a propeller shaft. */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "interface payload: the sources state power per drive unit pair, not per shaft";
                resolveBy = "detailed";
            }
        }
    }

    item def TorpedoFireCommand {
        doc /* Torpedo firing command sent to one torpedo tube. */
        attribute tubeIndex : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "interface payload: the sources do not state a firing-command format";
                resolveBy = "detailed";
            }
        }
    }

    port def ShaftPowerPort {
        doc /* Directed shaft-power output port (connect to `Conjugated<ShaftPowerPort>`). */
        out item power : ShaftPower;
    }

    port def TorpedoFirePort {
        doc /* Directed torpedo fire output port (connect to `Conjugated<TorpedoFirePort>`). */
        out item fire : TorpedoFireCommand;
    }

    abstract interface def TypeViiUboatChannel {
        doc /* Abstract parent of the Type VII interfaces. */
    }

    interface def DriveShaftLink :> TypeViiUboatChannel {
        doc /* Typed interface carrying shaft power. */
        end source : ShaftPowerPort;
        end sink : ~ShaftPowerPort;
    }

    interface def TorpedoFireLink :> TypeViiUboatChannel {
        doc /* Typed interface carrying torpedo fire commands. */
        end source : TorpedoFirePort;
        end sink : ~TorpedoFirePort;
    }
}

package TypeViiUboatRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'TVII-REQ-001'> OperatingDepthReq {
        doc /* Operating depth limit for the Type VII boat. */
        @Rationale {
            text = "Source: German submarine U-47 (1938) › Design (line 11): \"The boat was capable of operating at depths of up to 230 m.\"";
        }
        attribute maxOperatingDepth : Real default 230.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m." */
        }
        attribute measuredOperatingDepth : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredOperatingDepth <= maxOperatingDepth }
    }

    requirement def <'TVII-REQ-002'> TurningCircleReq {
        doc /* VIIB requirement: smaller turning circle. */
        @TbdMetadata::TBD {
            category = "element";
            reason = "the source names a smaller turning circle as a goal but gives no circle diameter";
            resolveBy = "preliminary";
        }
        @Rationale {
            text = "Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"";
        }
        attribute maxTurningCircle : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source names a smaller turning circle as a goal but gives no circle diameter";
                resolveBy = "detailed";
            }
        }
        attribute measuredTurningCircle : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredTurningCircle <= maxTurningCircle }
    }

    requirement def <'TVII-REQ-003'> SurfaceSpeedReq {
        doc /* VIIB requirement: better surface speed. */
        @TbdMetadata::TBD {
            category = "element";
            reason = "the source names better surface speed as a goal but gives no speed threshold";
            resolveBy = "preliminary";
        }
        @Rationale {
            text = "Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"";
        }
        attribute minSurfaceSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source names better surface speed as a goal but gives no speed threshold";
                resolveBy = "detailed";
            }
        }
        attribute measuredSurfaceSpeed : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredSurfaceSpeed >= minSurfaceSpeed }
    }

    requirement def <'TVII-REQ-004'> RangeReq {
        doc /* VIIB requirement: larger range. */
        @TbdMetadata::TBD {
            category = "element";
            reason = "the source names larger range as a goal but gives no range threshold";
            resolveBy = "preliminary";
        }
        @Rationale {
            text = "Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"";
        }
        attribute minRange : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source names larger range as a goal but gives no range threshold";
                resolveBy = "detailed";
            }
        }
        attribute measuredRange : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredRange >= minRange }
    }

    requirement def <'TVII-REQ-005'> TorpedoCapacityReq {
        doc /* VIIB requirement: more torpedoes. */
        @TbdMetadata::TBD {
            category = "element";
            reason = "the source names more torpedoes as a goal but gives no torpedo count threshold";
            resolveBy = "preliminary";
        }
        @Rationale {
            text = "Source: Type VII submarine › Subclasses › Type VIIB (line 43): \"Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.\"";
        }
        attribute minTorpedoes : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source names more torpedoes as a goal but gives no torpedo count threshold";
                resolveBy = "detailed";
            }
        }
        attribute measuredTorpedoes : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredTorpedoes >= minTorpedoes }
    }
}

package TypeViiUboatSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): Type VII component, variant and unit definitions. */
    private import ScalarValues::*;
    private import TypeViiUboatTypes::*;
    private import SI::*;

    part def TorpedoTube {
        doc /* Torpedo tube (four bow tubes and one stern tube on every Type VII). */
        port fireIn : ~TorpedoFirePort;
    }

    part def DoubleActingMotor {
        doc /* Double-acting electric motor for submerged propulsion. */
        attribute ratedPower : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives 750 PS for the two motors together, not per motor";
                resolveBy = "detailed";
            }
        }
        port driveOut : ShaftPowerPort;
    }

    part def DieselM6V40 {
        doc /* MAN M6V40/46 surface diesel (Type VIIA). */
        attribute ratedPower : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives 2300 bhp for the two engines together, not per engine";
                resolveBy = "detailed";
            }
        }
        port driveOut : ShaftPowerPort;
    }

    part def DieselF46 {
        doc /* Germaniawerft F46 supercharged surface diesel (Type VIIB and VIIC family). */
        attribute ratedPower : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives combined power for the two engines (PS or bhp), not per engine";
                resolveBy = "detailed";
            }
        }
        port driveOut : ShaftPowerPort;
    }

    abstract part def TypeViiBoat {
        doc /* Shared Type VII boat definition: hull dimensions, depth, torpedo tubes and motors. */
        attribute overallLength : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant: each variant states its own overall length";
                resolveBy = "detailed";
            }
        }
        attribute beam : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant: each variant states its own beam";
                resolveBy = "detailed";
            }
        }
        attribute draught : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant: each variant states its own draught";
                resolveBy = "detailed";
            }
        }
        attribute surfaceDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant: each variant states its own surface displacement";
                resolveBy = "detailed";
            }
        }
        attribute submergedDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by variant: each variant states its own submerged displacement";
                resolveBy = "detailed";
            }
        }
        attribute maxOperatingDepth : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the sources state operating depth for the units U-47 and U-96 only, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute maxSurfaceSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by unit: each unit states its own maximum surface speed";
                resolveBy = "detailed";
            }
        }
        attribute maxSubmergedSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by unit: each unit states its own maximum submerged speed";
                resolveBy = "detailed";
            }
        }
        attribute surfacedRange : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by unit: each unit states its own surfaced range";
                resolveBy = "detailed";
            }
        }
        part torpedoTube[5] : TorpedoTube;
        part motor[2] : DoubleActingMotor;
        satisfy requirement : TypeViiUboatRequirements::OperatingDepthReq;
    }

    part def TypeViiA :> TypeViiBoat {
        doc /* Type VIIA variant. */
        attribute :>> overallLength default 64.51 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIA (line 29): "A Type VIIA U-boat had an overall length of 64.51 m, a beam of 5.85 m and a draft of 4.37 m." */
        }
        attribute :>> beam default 5.85 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIA (line 29): "A Type VIIA U-boat had an overall length of 64.51 m, a beam of 5.85 m and a draft of 4.37 m." */
        }
        attribute :>> draught default 4.37 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIA (line 29): "A Type VIIA U-boat had an overall length of 64.51 m, a beam of 5.85 m and a draft of 4.37 m." */
        }
        attribute :>> surfaceDisplacement default 626000.0 [kg] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIA (line 29): "On the surface a Type VIIA displaced 626 t, and submerged 745 t." (626 t = 626000 kg) */
        }
        attribute :>> submergedDisplacement default 745000.0 [kg] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIA (line 29): "On the surface a Type VIIA displaced 626 t, and submerged 745 t." (745 t = 745000 kg) */
        }
        part diesel[2] : DieselM6V40;
    }

    part def TypeViiB :> TypeViiBoat {
        doc /* Type VIIB variant. */
        attribute :>> overallLength {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives only a 2 m hull extension over Type VIIA, not an absolute length";
                resolveBy = "detailed";
            }
        }
        attribute :>> surfaceDisplacement {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives only a 120 t increase in surface displacement over Type VIIA, not an absolute value";
                resolveBy = "detailed";
            }
        }
        part diesel[2] : DieselF46;
        satisfy requirement : TypeViiUboatRequirements::TurningCircleReq;
        satisfy requirement : TypeViiUboatRequirements::SurfaceSpeedReq;
        satisfy requirement : TypeViiUboatRequirements::RangeReq;
        satisfy requirement : TypeViiUboatRequirements::TorpedoCapacityReq;
    }

    part def TypeViiC :> TypeViiBoat {
        doc /* Type VIIC variant (sonar-capable frame section). */
        attribute :>> overallLength {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the sources give Type VIIC length only per unit, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute :>> surfaceDisplacement {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the sources give Type VIIC surface displacement only per unit, not for the class";
                resolveBy = "detailed";
            }
        }
        part diesel[2] : DieselF46;
    }

    part def TypeViiC41 :> TypeViiC {
        doc /* Type VIIC/41: strengthened pressure hull for greater diving depth. */
        attribute :>> maxOperatingDepth {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives only a 20% diving-depth increase over Type VIIC, not an absolute depth";
                resolveBy = "detailed";
            }
        }
    }

    part def TypeViiC42 :> TypeViiC {
        doc /* Type VIIC/42: thicker pressure hull, wider beam, lengthened hull. */
        attribute :>> beam default 5.0 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/42 (line 61): "needing an increase from 4.7 m to 5 m in beam" */
        }
        attribute :>> surfaceDisplacement {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives hull weight (68.3 t to 154.3 t), not surface displacement";
                resolveBy = "detailed";
            }
        }
    }

    part def TypeViiD :> TypeViiC {
        doc /* Type VIID: SMA minelayer, a 9.8 m section with five mineshafts added to the Type VIIC. */
        attribute :>> overallLength {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives only a 9.8 m section added to the Type VIIC, not a total length";
                resolveBy = "detailed";
            }
        }
    }

    part def TypeViiE :> TypeViiC {
        doc /* Type VIIE: design-only project to try lightweight Deutz V12 two-stroke diesels in a Type VIIC; never built. */
    }

    part def TypeViiF :> TypeViiC {
        doc /* Type VIIF: torpedo supply boat, an extra compartment added to the Type VIIC. */
        attribute :>> surfaceDisplacement {
            @TbdMetadata::TBD {
                category = "value";
                reason = "the source gives a 1084 t weight without saying surface or submerged";
                resolveBy = "detailed";
            }
        }
    }

    part def U47 :> TypeViiB {
        doc /* U-47, built as a Type VIIB. */
        attribute :>> overallLength default 66.50 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "She had a total length of 66.50 m" */
        }
        attribute :>> beam default 6.20 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a beam of 6.20 m" */
        }
        attribute :>> draught default 4.74 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a draught of 4.74 m" */
        }
        attribute :>> surfaceDisplacement default 753000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface and 857 t while submerged." (753 t = 753000 kg) */
        }
        attribute :>> submergedDisplacement default 857000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface and 857 t while submerged." (857 t = 857000 kg) */
        }
        attribute :>> maxSurfaceSpeed default 9.2086 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a maximum surface speed of 17.9 kn" (17.9 kn = 9.2086 m/s) */
        }
        attribute :>> maxSubmergedSpeed default 4.1156 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (8 kn = 4.1156 m/s) */
        }
        attribute :>> surfacedRange default 16112400.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "when surfaced, she could travel 8700 nmi at 10 kn" (8700 nmi = 16112400 m) */
        }
        attribute :>> maxOperatingDepth default 230.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m." */
        }
    }

    part def U96 :> TypeViiC {
        doc /* U-96, built as a Type VIIC. */
        attribute :>> overallLength default 67.10 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m" */
        }
        attribute :>> beam default 6.20 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a beam of 6.20 m" */
        }
        attribute :>> draught default 4.74 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a draught of 4.74 m" */
        }
        attribute :>> surfaceDisplacement default 769000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface and 871 t while submerged." (769 t = 769000 kg) */
        }
        attribute :>> submergedDisplacement default 871000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface and 871 t while submerged." (871 t = 871000 kg) */
        }
        attribute :>> maxSurfaceSpeed default 9.1057 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a maximum surface speed of 17.7 kn" (17.7 kn = 9.1057 m/s) */
        }
        attribute :>> maxSubmergedSpeed default 3.9098 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (7.6 kn = 3.9098 m/s) */
        }
        attribute :>> surfacedRange default 15742000.0 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "when surfaced, she could travel 8500 nmi at 10 kn" (8500 nmi = 15742000 m) */
        }
        attribute :>> maxOperatingDepth default 230.0 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "The boat was capable of operating at depths of up to 230 m." */
        }
    }
}

package TypeViiUboatContext {
    doc /* STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the product line. */
    private import TypeViiUboatTypes::*;
    private import TypeViiUboatSubsystems::*;

    part def TypeViiUboatSystem {
        doc /* Top-level Type VII product-line context: the individual units modeled from the sources. */
        part typeViiA : TypeViiA;
        part typeViiC41 : TypeViiC41;
        part typeViiC42 : TypeViiC42;
        part typeViiD : TypeViiD;
        part typeViiE : TypeViiE;
        part typeViiF : TypeViiF;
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
