package TypeViiUboatTypes {
    doc /* STEP 1 of 4 — Layer 1 (`TypeViiUboatTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    item def ShaftPowerSignal {
        doc /* Shaft power handed from a prime mover (diesel engine or electric motor) to a propeller shaft. */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "skeleton: shaft power is a fill-phase value";
                resolveBy = "detailed";
            }
        }
    }

    item def AirSupplySignal {
        doc /* Combustion air supplied to the diesel engines (snorkel mast or hull air intake). */
        attribute flowVelocity : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "skeleton: KB gives no air flow figure";
                resolveBy = "detailed";
            }
        }
    }

    port def ShaftPowerPort {
        doc /* Shaft power output port (connect to `Conjugated<ShaftPowerPort>`). */
        out item shaft : ShaftPowerSignal;
    }

    port def AirSupplyPort {
        doc /* Combustion air output port (connect to `Conjugated<AirSupplyPort>`). */
        out item air : AirSupplySignal;
    }

    interface def ShaftLink {
        doc /* Typed interface carrying shaft power from a prime mover to the propeller shaft. */
        end source : ShaftPowerPort;
        end sink : ~ShaftPowerPort;
    }

    interface def AirLink {
        doc /* Typed interface carrying combustion air from the snorkel to a diesel engine. */
        end source : AirSupplyPort;
        end sink : ~AirSupplyPort;
    }
}

package TypeViiUboatRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`TypeViiUboatRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'REQ-HUL-001'> DivingDepthReq {
        doc /* Diving depth limit stated for the Type VII boats. */
        @Rationale {
            text = "Source: German submarine U-47 (1938) › Design (line 11): \"The boat was capable of operating at depths of up to 230 m.\"";
        }
        attribute maxDepth : Real default 230.0 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "The boat was capable of operating at depths of up to 230 m." */
        }
        attribute measuredDepth : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { maxDepth <= measuredDepth }
    }

    requirement def <'REQ-SNK-001'> SnorkelSpeedReq {
        doc /* Snorkel speed limit with the snorkel raised. */
        @Rationale {
            text = "Source: Submarine snorkel › Operational limitations (line 25): \"U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube.\"";
        }
        attribute maxSpeed : Real default 3.087 [m/s] {
            doc /* Source: Submarine snorkel › Operational limitations (line 25): "U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube." (6 kn converted to m/s at 0.514444 m/s per kn) */
        }
        attribute measuredSpeed : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredSpeed <= maxSpeed }
    }
}

package TypeViiUboatSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`TypeViiUboatSubsystems`): Type VII hardware, classes and boat instances. */
    private import TypeViiUboatTypes::*;
    private import ScalarValues::*;
    private import SI::*;

    part def PressureHull {
        doc /*
            Single-hull pressure hull (outer hull is the pressure hull).
            Provenance: Type VII submarine › Design (line 11)
        */
        attribute hullThickness : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies by class: VIIC value set on TypeViiC; VIIB thickness not stated in the KB";
                resolveBy = "detailed";
            }
        }
        satisfy requirement : TypeViiUboatRequirements::DivingDepthReq;
    }

    part def DieselEngine {
        doc /*
            Diesel engine for surface propulsion and battery charging.
            KB gives 2800 to 3200 PS total for the pair of diesels, not per engine.
            Provenance: German submarine U-47 (1938) › Design (line 11)
        */
        attribute powerMin : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "per-engine power not stated: KB gives 2800 PS total for the pair";
                resolveBy = "detailed";
            }
        }
        attribute powerMax : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "per-engine power not stated: KB gives 3200 PS total for the pair";
                resolveBy = "detailed";
            }
        }
        port shaftOut : ShaftPowerPort;
        port airIn : ~AirSupplyPort;
    }

    part def ElectricMotor {
        doc /*
            Double-acting electric motor for submerged propulsion.
            KB gives 750 PS total for the pair of motors, not per motor.
            Provenance: German submarine U-47 (1938) › Design (line 11)
        */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "per-motor power not stated: KB gives 750 PS total for the pair";
                resolveBy = "detailed";
            }
        }
        port shaftOut : ShaftPowerPort;
    }

    part def Battery {
        doc /*
            Storage batteries feeding the electric motors.
            Provenance: U-boat › Interwar years (1919–1939) › U-Boat design and layout (line 123)
        */
        attribute capacity : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "capacity not stated in any Type VII source in the KB";
                resolveBy = "detailed";
            }
        }
    }

    part def Snorkel {
        doc /*
            Retractable snorkel supplying combustion air to the diesels at periscope depth.
            Provenance: Type VII submarine › Design (line 11); U-boat › World War II › Schnorkel (line 145)
        */
        port airOut : AirSupplyPort;
        satisfy requirement : TypeViiUboatRequirements::SnorkelSpeedReq;
    }

    part def TorpedoTube {
        doc /*
            Bow or stern 53.3 cm torpedo tube.
            Provenance: Type VII submarine › Armament (line 21)
        */
        attribute diameter : Real default 0.533 [m] {
            doc /* Source: Type VII submarine › Armament (line 21): "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes." */
        }
    }

    abstract part def Torpedo {
        doc /*
            Abstract torpedo carried by the Type VII boats.
            Provenance: G7e torpedo (line 3)
        */
        attribute diameter : Real default 0.5334 [m] {
            doc /* Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length." */
        }
        attribute length : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "length varies by variant: set on each torpedo";
                resolveBy = "detailed";
            }
        }
        attribute runningDistance : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "running distance varies by variant and speed: set on each torpedo";
                resolveBy = "detailed";
            }
        }
    }

    part def G7aTorpedo :> Torpedo {
        doc /*
            Steam (wet-heater) torpedo G7a(TI). Standard issue; used mainly at night on U-boats.
            Provenance: G7a torpedo › Technical data for G7a(TI) torpedo (line 97)
        */
        attribute :>> length default 7.163 [m] {
            doc /* Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm" */
        }
        attribute :>> runningDistance default 7500.0 [m] {
            doc /* Source: G7a torpedo › Technical data for G7a(TI) torpedo (line 97): "Max running distance: 12000 m (30 kn) / 7500 m (40 kn) / 5000 m (44 kn)" (7500 m is the 40 kn setting) */
        }
    }

    part def G7eTorpedo :> Torpedo {
        doc /*
            Electric torpedo G7e (TII / TIII).
            Provenance: G7e torpedo (line 3)
        */
        attribute :>> length default 7.2 [m] {
            doc /* Source: G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length." */
        }
        attribute :>> runningDistance default 5000.0 [m] {
            doc /* Source: G7e torpedo (line 3): "Range for the TIII was the same as the TII, at 5000 m." (TIIIa reached 7500 m) */
        }
    }

    part def DeckGun {
        doc /*
            8.8 cm SK C/35 quick-firing deck gun.
            Provenance: 8.8 cm SK C/35 naval gun › Description (line 7)
        */
        attribute mass : Real default 776.0 [kg] {
            doc /* Source: 8.8 cm SK C/35 naval gun › Description (line 7): "The 8.8 cm SK C/35 gun weighed 776 kg" */
        }
        attribute length : Real default 3.985 [m] {
            doc /* Source: 8.8 cm SK C/35 naval gun › Description (line 7): "had an overall length of 3.985 m" */
        }
        attribute muzzleVelocity : Real default 700.0 [m/s] {
            doc /* Source: 8.8 cm SK C/35 naval gun › Description (line 7): "A 2.82 kg propellent charge produced muzzle velocity of 700 m/s" */
        }
        attribute ammunitionAllowance : Real default 220.0 {
            doc /* Source: 8.8 cm SK C/35 naval gun › History › Naval guns (line 25): "with a nominal ammunition allowance of 220 rounds" */
        }
    }

    abstract part def TypeViiBoat {
        doc /*
            Shared Type VII hardware (abstract class of the Type VII boats).
            Provenance: Type VII submarine › Armament (line 21)
        */
        attribute surfaceDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "class value, varies by boat: set on each boat instance";
                resolveBy = "detailed";
            }
        }
        attribute submergedDisplacement : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "class value, varies by boat: set on each boat instance";
                resolveBy = "detailed";
            }
        }
        attribute totalLength : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "class value, varies by boat: set on each boat instance";
                resolveBy = "detailed";
            }
        }
        attribute pressureHullLength : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "class value, varies by boat: set on each boat instance";
                resolveBy = "detailed";
            }
        }
        attribute maxSurfaceSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "class value, varies by boat: set on each boat instance";
                resolveBy = "detailed";
            }
        }
        attribute maxSubmergedSpeed : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "class value, varies by boat: set on each boat instance";
                resolveBy = "detailed";
            }
        }
        part pressureHull : PressureHull;
        part diesel[2] : DieselEngine;
        part motor[2] : ElectricMotor;
        part battery : Battery;
        part snorkel : Snorkel;
        part bowTube[4] : TorpedoTube;
        part sternTube : TorpedoTube;
        part g7a : G7aTorpedo;
        part g7e : G7eTorpedo;
        part deckGun : DeckGun;
    }

    part def TypeViiB :> TypeViiBoat {
        doc /*
            Type VIIB class (larger range via saddle tanks, rudder behind each propeller).
            Provenance: Type VII submarine › Subclasses › Type VIIB (line 39)
        */
        attribute saddleTankFuel : Real default 40000.0 [kg] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIB (line 39): "saddle tanks with 40 t of fuel added 2500 nmi of range at 10 kn" */
        }
    }

    part def TypeViiC :> TypeViiBoat {
        doc /*
            Type VIIC class (sonar-space enlarged Type VII; sonar was not installed on any Type VII).
            Provenance: Type VII submarine › Subclasses › Type VIIC (line 47)
        */
        attribute sonarFrameSection : Real default 0.6 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIC (line 47): "A full frame section of 0.6 m was added in the control room to provide space for a sonar room" */
        }
        attribute hullThickness : Real default 0.0185 [m] {
            doc /* Source: Type VII submarine › Subclasses › Type VIIC › Type VIIC/41 (line 55): "By increasing the thickness of the hull from 18.5 mm to 21 mm mm, diving depth increased by 20%." (18.5 mm is the VIIC hull before the VIIC/41 change) */
        }
    }

    part def U47 :> TypeViiB {
        doc /*
            Boat instance U-47, a Type VIIB. Built by Friedrich Krupp Germaniawerft in Kiel (yard number 582), laid down 25 February 1937, commissioned 17 December 1938 into the 7th U-boat Flotilla.
            Armament (article Design, line 11): four bow and one stern 53.3 cm tube, fourteen torpedoes, one 8.8 cm SK C/35, one 2 cm C/30 AA gun, 220 rounds. Complement 44 to 60.
            Fate (article line 3): sank 31 enemy vessels; disappeared March 1941 with 45 crew presumed dead.
            Provenance: German submarine U-47 (1938) (line 3)
        */
        attribute :>> surfaceDisplacement default 753000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "U-47 had a displacement of 753 t when at the surface" */
        }
        attribute :>> submergedDisplacement default 857000.0 [kg] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "857 t while submerged" */
        }
        attribute :>> totalLength default 66.5 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "She had a total length of 66.50 m" */
        }
        attribute :>> pressureHullLength default 48.8 [m] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a pressure hull length of 48.80 m" */
        }
        attribute :>> maxSurfaceSpeed default 9.209 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a maximum surface speed of 17.9 kn" (converted at 0.514444 m/s per kn) */
        }
        attribute :>> maxSubmergedSpeed default 4.116 [m/s] {
            doc /* Source: German submarine U-47 (1938) › Design (line 11): "a maximum submerged speed of 8 kn" (converted at 0.514444 m/s per kn) */
        }
    }

    part def U96 :> TypeViiC {
        doc /*
            Boat instance U-96, a Type VIIC. Built by Germaniawerft in Kiel (yard number 601), keel laid 16 September 1939, commissioned 14 September 1940 under Heinrich Lehmann-Willenbrock.
            Armament (article Design, line 9): five 53.3 cm tubes (four bow, one stern), fourteen torpedoes, one 8.8 cm SK C/35, 220 rounds, one 2 cm C/30 AA gun. Complement 44 to 60.
            Fate (article line 3): eleven patrols, 27 ships sunk; sunk by US bombs in the Wilhelmshaven pens on 30 March 1945.
            Provenance: German submarine U-96 (1940) › Design (line 9)
        */
        attribute :>> surfaceDisplacement default 769000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "U-96 had a displacement of 769 t when at the surface" */
        }
        attribute :>> submergedDisplacement default 871000.0 [kg] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "871 t while submerged" */
        }
        attribute :>> totalLength default 67.1 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "She had a total length of 67.10 m" */
        }
        attribute :>> pressureHullLength default 50.5 [m] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a pressure hull length of 50.50 m" */
        }
        attribute :>> maxSurfaceSpeed default 9.106 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a maximum surface speed of 17.7 kn" (converted at 0.514444 m/s per kn) */
        }
        attribute :>> maxSubmergedSpeed default 3.910 [m/s] {
            doc /* Source: German submarine U-96 (1940) › Design (line 9): "a maximum submerged speed of 7.6 kn" (converted at 0.514444 m/s per kn) */
        }
    }
}

package TypeViiUboatContext {
    doc /* STEP 4 of 4 — Layer 4 (`TypeViiUboatContext`): the single top-level context composing the boats. */
    private import TypeViiUboatTypes::*;
    private import TypeViiUboatSubsystems::*;

    part def TypeViiUboatSystem {
        doc /* Top-level context: the two modelled Type VII boats. */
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
