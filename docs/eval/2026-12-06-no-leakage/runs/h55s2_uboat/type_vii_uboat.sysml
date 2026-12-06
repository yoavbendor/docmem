package TypeViiUboatTypes {
    doc /* STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    item def ShaftPower {
        doc /*
            Shaft power delivered by a diesel engine or electric motor to a propeller shaft.
            No class-level value: the power is stated per boat on each boat part.
        */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "payload type: the power is a per-boat value, not a single class value";
                resolveBy = "detailed";
            }
        }
    }

    port def ShaftPowerPort {
        doc /* Directed shaft-power output port (connect to `Conjugated<ShaftPowerPort>`). */
        out item shaft : ShaftPower;
    }

    interface def ShaftPowerLink {
        doc /* Typed interface carrying shaft power from an engine or motor to a propeller shaft. */
        end source : ShaftPowerPort;
        end sink : ~ShaftPowerPort;
    }
}

package TypeViiUboatRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'REQ-VIIB-001'> TypeViiBTurningCircleReq {
        doc /* Type VIIB design requirement: a smaller turning circle (one of four formulated requirements). */
        @Rationale {
            text = "Source: Type VII submarine › Subclasses › Type VIIB (line 37): Four requirements were formulated: a smaller turning circle, better surface speed, larger range and more torpedoes.";
        }
        attribute maxTurningCircle : Real {
            doc /* LIMIT: the sources name the aim (a smaller turning circle) but give no numeric limit. */
            @TbdMetadata::TBD {
                category = "value";
                reason = "no numeric turning-circle limit in the sources read; the sources state only the aim";
                resolveBy = "detailed";
            }
        }
        attribute measuredTurningCircle : Real {
            doc /* [evidence] EVIDENCE: no default; a verification case supplies it. */
        }
        require constraint { measuredTurningCircle <= maxTurningCircle }
    }

    requirement def <'REQ-AGN-001'> AngloGermanTonnageReq {
        doc /* Anglo-German Naval Agreement: total U-boat tonnage limit relative to British submarine tonnage. */
        @Rationale {
            text = "Source: Type VII submarine › Design (line 11): Germany promised to limit the total tonnage of German U-boats to 45% of total tonnage of British submarines.";
        }
        attribute maxTonnageRatio : Real default 0.45 {
            doc /*
                LIMIT: 45% of British submarine tonnage, as a dimensionless ratio.
                Source: Type VII submarine › Design (line 11): "Germany promised to limit the total tonnage of German U-boats to 45% of total tonnage of British submarines."
            */
        }
        attribute measuredTonnageRatio : Real {
            doc /* [evidence] EVIDENCE: no default; a fleet tonnage count supplies it. */
        }
        require constraint { measuredTonnageRatio <= maxTonnageRatio }
    }

    requirement def <'REQ-DEP-001'> OperatingDepthReq {
        doc /* Operating-depth limit of the Type VII boats (U-47 and U-96 both state 230 m). */
        @Rationale {
            text = "Source: German submarine U-47 (1938) › Design (line 13): The boat was capable of operating at depths of up to 230 m.";
        }
        attribute maxOperatingDepth : Real default 230.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "The boat was capable of operating at depths of up to 230 m." */
        }
        attribute measuredOperatingDepth : Real {
            doc /* [evidence] EVIDENCE: no default; a depth test supplies it. */
        }
        require constraint { measuredOperatingDepth <= maxOperatingDepth }
    }
}

package TypeViiUboatSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): reusable subsystem blueprints (`part def`). */
    private import ScalarValues::*;
    private import TypeViiUboatTypes::*;
    private import TypeViiUboatRequirements::*;
    private import SI::*;

    part def TorpedoTube {
        doc /* Torpedo tube (53.3 cm). */
        attribute caliber : Real default 0.533 [m] {
            doc /* Source: Type VII submarine › Armament (line 17): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes." */
        }
    }

    part def DeckGun {
        doc /* Quick-firing deck gun. */
        attribute caliber : Real default 0.088 [m] {
            doc /* Source: Type VII submarine › Armament (line 17): "The Type VII mounted an 8.8 cm quick-firing deck gun." */
        }
        attribute rounds : Real default 220.0 {
            doc /* Source: 8.8 cm SK C/35 naval gun › History › Naval guns (line 25): "The SK C/35 was designed for the prototype VIIA boats of 1935 with a nominal ammunition allowance of 220 rounds." */
        }
        attribute gunMass : Real default 776.0 [kg] {
            doc /* Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg and had an overall length of 3.985 m" (776 kg) */
        }
        attribute gunLength : Real default 3.985 [m] {
            doc /* Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg and had an overall length of 3.985 m" (3.985 m) */
        }
    }

    part def AntiAircraftGun {
        doc /* Anti-aircraft gun. */
        attribute caliber : Real default 0.02 [m] {
            doc /* Source: Type VII submarine › Armament (line 17): "Type VII U-boats received one 2 cm C/30 anti-aircraft gun" */
        }
    }

    part def DieselEngine {
        doc /* Diesel engine (surfaced propulsion). */
        port shaftOut : ShaftPowerPort;
    }

    part def ElectricMotor {
        doc /* Electric motor (submerged propulsion). */
        port shaftOut : ShaftPowerPort;
    }

    part def PropellerShaft {
        doc /* Propeller shaft fed by one diesel engine and one electric motor. */
        attribute propellerDiameter : Real default 1.23 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "She had two shafts and two 1.23 m propellers." */
        }
        port dieselIn : ~ShaftPowerPort;
        port motorIn : ~ShaftPowerPort;
    }

    abstract part def TypeViiBoat {
        doc /* Common Type VII boat (product-line base): shared fit, wiring and per-boat values. */
        attribute length : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the class page gives no overall length; the per-boat value is on each boat";
                resolveBy = "detailed";
            }
        }
        attribute beam : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the class page gives no beam; the per-boat value is on each boat";
                resolveBy = "detailed";
            }
        }
        attribute draught : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the class page gives no draught; the per-boat value is on each boat";
                resolveBy = "detailed";
            }
        }
        attribute surfaceDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the class page gives no surfaced displacement; the per-boat value is on each boat";
                resolveBy = "detailed";
            }
        }
        attribute submergedDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the class page gives no submerged displacement; the per-boat value is on each boat";
                resolveBy = "detailed";
            }
        }
        attribute maxSurfaceSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the class page gives no surface speed; the per-boat value is on each boat";
                resolveBy = "detailed";
            }
        }
        attribute maxSubmergedSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the class page gives no submerged speed; the per-boat value is on each boat";
                resolveBy = "detailed";
            }
        }
        attribute maxOperatingDepth : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the operating depth is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute torpedoLoad : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the torpedo load is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute complementMin : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the complement is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute complementMax : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the complement is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute surfacedRange : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the surfaced range is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute submergedRange : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the submerged range is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute dieselPowerMin : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the diesel power is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute dieselPowerMax : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the diesel power is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        attribute electricMotorPower : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by model: the motor power is stated per boat, not for the class";
                resolveBy = "detailed";
            }
        }
        part dieselEngine[2] : DieselEngine {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "The submarine was powered by two Germaniawerft F46 four-stroke, six-cylinder supercharged diesel engines" */
        }
        part electricMotor[2] : ElectricMotor {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "two AEG GU 460/8-276 double-acting electric motors" */
        }
        part propellerShaft[2] : PropellerShaft {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "She had two shafts and two 1.23 m propellers." */
        }
        part bowTorpedoTube[4] : TorpedoTube {
            doc /* Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes" */
        }
        part sternTorpedoTube[1] : TorpedoTube {
            doc /* Source: Type VII submarine › Armament (line 17): "four bow and one stern 53.3 cm torpedo tubes" */
        }
        part deckGun : DeckGun;
        part aaGun : AntiAircraftGun;
        interface dieselEngine1ToShaft1 : ShaftPowerLink connect dieselEngine.shaftOut to propellerShaft.dieselIn;
        interface dieselEngine2ToShaft2 : ShaftPowerLink connect dieselEngine.shaftOut to propellerShaft.dieselIn;
        interface electricMotor1ToShaft1 : ShaftPowerLink connect electricMotor.shaftOut to propellerShaft.motorIn;
        interface electricMotor2ToShaft2 : ShaftPowerLink connect electricMotor.shaftOut to propellerShaft.motorIn;
    }

    abstract part def TypeViiA :> TypeViiBoat {
        doc /* Type VIIA class (abstract variant; per-boat values redefined on the class). */
        attribute :>> length default 64.51 [m] {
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
        attribute :>> maxSurfaceSpeed default 8.2311 [m/s] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIA (line 29): "which gave a maximum speed of 16 kn" (16 kn = 8.2311 m/s) */
        }
        attribute :>> maxSubmergedSpeed default 4.1156 [m/s] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIA (line 29): "Maximum submerged speed was 8 kn" (8 kn = 4.1156 m/s) */
        }
    }

    abstract part def TypeViiB :> TypeViiBoat {
        doc /* Type VIIB class: four design requirements formulated (see REQ-VIIB-001). */
        satisfy requirement : TypeViiBTurningCircleReq;
    }

    abstract part def TypeViiC :> TypeViiBoat {
        doc /* Type VIIC class (sonar-space variant; the base for U-96). */
    }

    abstract part def TypeViiF :> TypeViiC {
        doc /* Type VIIF class: torpedo-supply variant of the Type VIIC (extra compartment, 20 torpedoes). */
        attribute :>> surfaceDisplacement default 1084000.0 [kg] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIF (line 81): "The Type VIIF had the same engines as the Type VIIC, but at 1084 t was much heavier." (1084 t = 1084000 kg) */
        }
        attribute :>> torpedoLoad default 20.0 {
            doc /* Source: Type VII submarine › Subclasses › Type VIIF (line 79): "The extra compartment measured 10.5 m and had an extra torpedo hatch to load 20 torpedoes, which were stored in four banks." */
        }
    }

    abstract part def TypeViiD :> TypeViiC {
        doc /* Type VIID class: SMA minelayer variant of the Type VIIC (added mineshaft section). */
        attribute extraSectionLength : Real default 9.8 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIID (line 71): "the Type VIIC was developed into a Type VIID SMA minelayer by simply adding a 9.8 m section with five mineshafts" */
        }
    }

    part def U47 :> TypeViiB {
        doc /* U-47, a Type VIIB built to the class blueprint. */
        attribute :>> length default 66.5 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "She had a total length of 66.50 m" */
        }
        attribute :>> beam default 6.2 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "a beam of 6.20 m" */
        }
        attribute :>> draught default 4.74 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "and a draught of 4.74 m" */
        }
        attribute :>> surfaceDisplacement default 753000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "U-47 had a displacement of 753 t when at the surface" (753 t = 753000 kg) */
        }
        attribute :>> submergedDisplacement default 857000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "857 t while submerged" (857 t = 857000 kg) */
        }
        attribute :>> maxSurfaceSpeed default 9.2086 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "a maximum surface speed of 17.9 kn" (17.9 kn = 9.2086 m/s) */
        }
        attribute :>> maxSubmergedSpeed default 4.1156 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "a maximum submerged speed of 8 kn" (8 kn = 4.1156 m/s) */
        }
        attribute :>> maxOperatingDepth default 230.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "The boat was capable of operating at depths of up to 230 m." */
        }
        attribute :>> torpedoLoad default 14.0 {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "U-47 was fitted with five 53.3 cm torpedo tubes (four fitted at the bow and one at the stern), fourteen torpedoes" */
        }
        attribute :>> complementMin default 44.0 {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "The boat had a complement of between forty-four and sixty." */
        }
        attribute :>> complementMax default 60.0 {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "The boat had a complement of between forty-four and sixty." */
        }
        attribute :>> surfacedRange default 16112400.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "when surfaced, she could travel 8700 nmi at 10 kn" (8700 nmi = 16112400 m) */
        }
        attribute :>> submergedRange default 166680.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "the boat could operate for 90 nmi at 4 kn" (90 nmi = 166680 m) */
        }
        attribute :>> dieselPowerMin default 2059396.5 [W] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS for use while surfaced" (2800 PS = 2059396.5 W) */
        }
        attribute :>> dieselPowerMax default 2353596.0 [W] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "producing a total of 2800 to 3200 PS for use while surfaced" (3200 PS = 2353596.0 W) */
        }
        attribute :>> electricMotorPower default 551624.1 [W] {
            doc /* Source: German submarine U-47 (1938) › Design (line 13): "two AEG GU 460/8-276 double-acting electric motors producing a total of 750 PS for use while submerged" (750 PS = 551624.1 W) */
        }
        satisfy requirement : OperatingDepthReq;
    }

    part def U96 :> TypeViiC {
        doc /* U-96, a Type VIIC built to the class blueprint. */
        attribute :>> length default 67.1 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "She had a total length of 67.10 m" */
        }
        attribute :>> beam default 6.2 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "a beam of 6.20 m" */
        }
        attribute :>> draught default 4.74 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "and a draught of 4.74 m" */
        }
        attribute :>> surfaceDisplacement default 769000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "U-96 had a displacement of 769 t when at the surface" (769 t = 769000 kg) */
        }
        attribute :>> submergedDisplacement default 871000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "871 t while submerged" (871 t = 871000 kg) */
        }
        attribute :>> maxSurfaceSpeed default 9.1057 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "a maximum surface speed of 17.7 kn" (17.7 kn = 9.1057 m/s) */
        }
        attribute :>> maxSubmergedSpeed default 3.9098 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "a maximum submerged speed of 7.6 kn" (7.6 kn = 3.9098 m/s) */
        }
        attribute :>> maxOperatingDepth default 230.0 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "The boat was capable of operating at depths of up to 230 m." */
        }
        attribute :>> torpedoLoad default 14.0 {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "U-96 was fitted with five 53.3 cm torpedo tubes (four fitted at the bow and one at the stern), fourteen torpedoes" */
        }
        attribute :>> complementMin default 44.0 {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "The boat had a complement of between forty-four and sixty." */
        }
        attribute :>> complementMax default 60.0 {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "The boat had a complement of between forty-four and sixty." */
        }
        attribute :>> surfacedRange default 15742000.0 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "she could travel 8500 nmi at 10 kn" (8500 nmi = 15742000 m) */
        }
        attribute :>> submergedRange default 148160.0 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "the boat could operate for 80 nmi at 4 kn" (80 nmi = 148160 m) */
        }
        attribute :>> dieselPowerMin default 2059396.5 [W] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "producing a total of 2800 to 3200 PS for use while surfaced" (2800 PS = 2059396.5 W) */
        }
        attribute :>> dieselPowerMax default 2353596.0 [W] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "producing a total of 2800 to 3200 PS for use while surfaced" (3200 PS = 2353596.0 W) */
        }
        attribute :>> electricMotorPower default 551624.1 [W] {
            doc /* Source: German submarine U-96 (1940) › Design (line 11): "two AEG GU 460/8–27 double-acting electric motors producing a total of 750 PS for use while submerged" (750 PS = 551624.1 W) */
        }
        satisfy requirement : OperatingDepthReq;
    }
}

package TypeViiUboatContext {
    doc /* STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boats. */
    private import TypeViiUboatTypes::*;
    private import TypeViiUboatSubsystems::*;
    private import TypeViiUboatRequirements::*;

    part def TypeViiUboatSystem {
        doc /* Top-level Type VII product-line context: the U-47 and U-96 instances. */
        part u47 : U47;
        part u96 : U96;
        satisfy requirement : AngloGermanTonnageReq;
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
