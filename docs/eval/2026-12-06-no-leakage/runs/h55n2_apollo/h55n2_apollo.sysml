package H55n2ApolloTypes {
    doc /* STEP 1 of 4 — Layer 1 (`H55n2ApolloTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    abstract interface def ApolloChannel {
        doc /* Abstract parent for the Apollo interfaces. */
    }

    item def StageLoad {
        doc /* Mechanical load carried across the Saturn V / spacecraft stack interface. */
        attribute load : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no stack-interface load is stated in the verified passages";
                resolveBy = "detailed";
            }
        }
    }

    item def PowerFlow {
        doc /* Electrical power carried across the CSM umbilical. */
        attribute power : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no umbilical power rating is stated in the verified passages";
                resolveBy = "detailed";
            }
        }
    }

    item def DockingLoad {
        doc /* Mechanical load carried across the CSM-LM docking interface. */
        attribute load : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no docking load is stated in the verified passages";
                resolveBy = "detailed";
            }
        }
    }

    port def StageInterfacePort {
        doc /* Directed stack port (Saturn V payload side). */
        out item stage : StageLoad;
    }

    port def PowerPort {
        doc /* Directed electrical port. */
        out item 'flow' : PowerFlow;
    }

    port def DockingPort {
        doc /* Directed docking port. */
        out item docking : DockingLoad;
    }

    interface def StageInterfaceLink :> ApolloChannel {
        doc /* Saturn V to spacecraft stack interface. */
        end source : StageInterfacePort;
        end sink : ~StageInterfacePort;
    }

    interface def PowerLink :> ApolloChannel {
        doc /* Service module to command module electrical umbilical. */
        end source : PowerPort;
        end sink : ~PowerPort;
    }

    interface def DockingLink :> ApolloChannel {
        doc /* CSM to LM docking interface. */
        end source : DockingPort;
        end sink : ~DockingPort;
    }
}

package H55n2ApolloRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`H55n2ApolloRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'REQ-LM-001'> SurfaceStayReq {
        doc /* Lunar module surface stay endurance (48 hours = 172800 s). */
        @Rationale {
            text = "Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): \"sufficient for a lunar surface stay of 48 hours initially\"";
        }
        attribute requiredSurfaceStay : Real default 172800.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "sufficient for a lunar surface stay of 48 hours initially" */
        }
        attribute measuredSurfaceStay : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { requiredSurfaceStay <= measuredSurfaceStay }
    }

    requirement def <'REQ-SV-001'> TliPayloadReq {
        doc /* Saturn V trans-lunar payload capability. */
        @Rationale {
            text = "Source: Saturn V › Specifications (line 63): \"could send about 43500 kg to the Moon\"";
        }
        attribute requiredTliPayload : Real default 43500.0 [kg] {
            doc /* Source: Saturn V › Specifications (line 63): "could send about 43500 kg to the Moon" */
        }
        attribute measuredTliPayload : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { requiredTliPayload <= measuredTliPayload }
    }

    requirement def <'REQ-SV-002'> LeoPayloadReq {
        doc /* Saturn V low Earth orbit payload capacity. */
        @Rationale {
            text = "Source: Saturn V › Specifications (line 63): \"with a low Earth orbit (LEO) payload capacity of about 140000 kg\"";
        }
        attribute requiredLeoPayload : Real default 140000.0 [kg] {
            doc /* Source: Saturn V › Specifications (line 63): "with a low Earth orbit (LEO) payload capacity of about 140000 kg" */
        }
        attribute measuredLeoPayload : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { requiredLeoPayload <= measuredLeoPayload }
    }
}

package H55n2ApolloSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`H55n2ApolloSubsystems`): reusable hardware definitions and the two mission parts. */
    private import ScalarValues::*;
    private import H55n2ApolloTypes::*;
    private import SI::*;

    part def F1Engine {
        doc /* Rocketdyne F-1 first-stage engine (five per S-IC). */
        attribute thrust : Real default 6672332.4 [N] {
            doc /* Source: Rocketdyne F-1 › Design (line 23): "generating 1500000 lbf of thrust" (1500000 lbf = 6672332.4 N) */
        }
    }

    part def J2Engine {
        doc /* Rocketdyne J-2 engine (five in the S-II, one in the S-IVB). */
        attribute restartHoldMin : Real default 5400.0 [s] {
            doc /* Source: Rocketdyne J-2 › Engine operation › Engine restart (line 121): "The hold time between cutoff and restart was from a minimum of 1.5 hours to a maximum of 6 hours" (1.5 h = 5400 s) */
        }
        attribute restartHoldMax : Real default 21600.0 [s] {
            doc /* Source: Rocketdyne J-2 › Engine operation › Engine restart (line 121): "The hold time between cutoff and restart was from a minimum of 1.5 hours to a maximum of 6 hours" (6 h = 21600 s) */
        }
    }

    abstract part def LaunchStage {
        doc /* Common launch-stage features, declared once; each stage redefines its values. */
        attribute thrust : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies per stage; each stage redefines thrust below";
                resolveBy = "detailed";
            }
        }
        attribute burnTime : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies per stage; each stage redefines burn time below";
                resolveBy = "detailed";
            }
        }
        attribute dryMass : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "varies per stage; each stage redefines dry mass below";
                resolveBy = "detailed";
            }
        }
    }

    part def SIcStage :> LaunchStage {
        doc /* S-IC first stage (Boeing; five F-1 engines). */
        attribute :>> thrust default 33361662.0 [N] {
            doc /* Source: Saturn V › Specifications (line 63): "It provided 7,500,000 lbf of thrust at sea level." (7,500,000 lbf = 33361662 N) */
        }
        attribute :>> burnTime default 150.0 [s] {
            doc /* Source: Saturn V › Specifications (line 63): "The S-IC had a burn time of approximately 150 seconds." */
        }
        attribute :>> dryMass default 137438.9 [kg] {
            doc /* Source: Saturn V › Specifications (line 63): "The S-IC had a dry mass of about 303000 lbs." (303000 lb = 137438.9 kg) */
        }
        part f1[5] : F1Engine {
            doc /* Source: Saturn V › Specifications (line 63): "powered by five Rocketdyne F-1 engines arrayed in a quincunx" */
        }
    }

    part def SIiStage :> LaunchStage {
        doc /* S-II second stage (North American Aviation; five J-2 engines). */
        attribute :>> thrust default 4448221.6 [N] {
            doc /* Source: Saturn V › Specifications › S-II second stage (line 87): "with 1000000 lbf of thrust in a vacuum" (1000000 lbf = 4448221.6 N) */
        }
        attribute :>> burnTime default 395.0 [s] {
            doc /* Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds." */
        }
        attribute :>> dryMass default 43091.3 [kg] {
            doc /* Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (95000 lb = 43091.3 kg) */
        }
        part j2[5] : J2Engine {
            doc /* Source: Saturn V › Specifications › S-II second stage (line 87): "it had five Rocketdyne J-2 engines" */
        }
    }

    part def SIvbStage :> LaunchStage {
        doc /* S-IVB third stage (single J-2, restartable for trans-lunar injection). */
        attribute :>> burnTime default 150.0 [s] {
            doc /* Source: Saturn V › Mission profile › S-IVB sequence (line 171): "The third stage burned for about 2.5 minutes" (2.5 min = 150 s) */
        }
        part j2[1] : J2Engine {
            doc /* Source: Saturn V › Mission profile › S-IVB sequence (line 171): "the S-IVB's single J-2 engine was ignited" */
        }
    }

    part def InstrumentUnit {
        doc /* Instrument Unit (guidance and sequencing ring above the S-IVB). */
        attribute mass : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "IU mass is not stated in the verified passages";
                resolveBy = "detailed";
            }
        }
    }

    part def SaturnV {
        doc /* Saturn V launch vehicle (three stages plus the Instrument Unit). */
        attribute leoPayloadMass : Real default 140000.0 [kg] {
            doc /* Source: Saturn V › Specifications (line 63): "with a low Earth orbit (LEO) payload capacity of about 140000 kg" */
        }
        part sIc : SIcStage;
        part sIi : SIiStage;
        part sIvb : SIvbStage;
        part iu : InstrumentUnit;
        port payloadPort : StageInterfacePort;
        satisfy requirement : H55n2ApolloRequirements::TliPayloadReq;
        satisfy requirement : H55n2ApolloRequirements::LeoPayloadReq;
    }

    part def ApolloGuidanceComputer {
        doc /* Apollo guidance computer (one in the CM, one in the LM; Block II). */
        attribute clockFrequency : Real default 2048000.0 [Hz] {
            doc /* Source: Apollo Guidance Computer › Design › Timing (line 51): "The AGC timing reference came from a 2.048 MHz crystal clock." */
        }
        attribute erasableWords : Real default 2048.0 {
            doc /* Source: Apollo Guidance Computer › Design › Memory (line 39): "The Block II computer had 2,048 words of erasable magnetic-core memory" */
        }
        attribute ropeWords : Real default 36864.0 {
            doc /* Source: Apollo Guidance Computer › Design › Memory (line 39): "36,864 words of read-only core rope memory" */
        }
    }

    part def ServicePropulsionEngine {
        doc /* Service propulsion system engine (CSM). */
        attribute thrust : Real default 91188.5 [N] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91188.5 N) */
        }
        attribute isp : Real default 314.0 [s] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s" */
        }
    }

    part def FuelCell {
        doc /* Electrical power system fuel cell (three per service module). */
        attribute ratedPower : Real default 1400.0 [W] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W) */
        }
        attribute voltage : Real default 30.0 [V] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells" */
        }
    }

    part def OxygenTank {
        doc /* Cryogenic liquid oxygen tank in the service module (two as flown on Apollo 11 and 13). */
        attribute propellantMass : Real default 147.9 [kg] {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (326 lb = 147.9 kg) */
        }
    }

    part def ServiceModule {
        doc /* Service module: propulsion, fuel cells and oxygen storage. */
        attribute spacecraftDeltaV : Real default 2804.2 [m/s] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Spacecraft delta-v: 9200 ft/s" (9200 ft/s = 2804.2 m/s) */
        }
        part sps : ServicePropulsionEngine;
        part fuelCell[3] : FuelCell;
        part o2Tank[2] : OxygenTank;
        port powerOut : PowerPort;
    }

    part def CommandModule {
        doc /* Command module: crew cabin and guidance computer. */
        attribute crewSize : Real default 3.0 {
            doc /* Source: Apollo command and service module (line 3): "carried a crew of three astronauts" */
        }
        part agc : ApolloGuidanceComputer;
        port powerIn : ~PowerPort;
    }

    part def CommandServiceModule {
        doc /* Command and service module (CSM). */
        attribute mass : Real default 24521.2 [kg] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (54060 lb = 24521.2 kg) */
        }
        part commandModule : CommandModule;
        part serviceModule : ServiceModule;
        port launchPort : ~StageInterfacePort;
        port dockingPort : DockingPort;
        interface smToCmUmbilical : PowerLink connect serviceModule.powerOut to commandModule.powerIn;
    }

    part def DescentPropulsionEngine {
        doc /* Descent Propulsion System engine (TRW LMDE, throttleable). */
        attribute thrust : Real default 45038.2 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf, throttleable between 10% and 60% of full thrust" (10125 lbf = 45038.2 N) */
        }
        attribute isp : Real default 311.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s" */
        }
        attribute throttleMin : Real default 0.1 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" (10% as fraction) */
        }
        attribute throttleMax : Real default 0.6 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" (60% as fraction) */
        }
    }

    part def LmDescentStage {
        doc /* LM descent stage: landing propulsion and four propellant tanks. */
        attribute propellantMass : Real default 8164.7 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb stored in four 67.3 ft3 propellant tanks" (18000 lb = 8164.7 kg) */
        }
        part dps : DescentPropulsionEngine;
    }

    part def AscentPropulsionEngine {
        doc /* Ascent Propulsion System engine (Bell LMAE). */
        attribute thrust : Real default 15568.8 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N) */
        }
        attribute isp : Real default 311.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS specific impulse: 311 isp" */
        }
        attribute propellantMass : Real default 2352.8 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (5187 lb = 2352.8 kg) */
        }
    }

    part def LmAscentStage {
        doc /* LM ascent stage: crew cabin, life support and ascent propulsion. */
        attribute crewCapacity : Real default 2.0 {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2" */
        }
        attribute dryMass : Real default 2150.0 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, dry: 4740 lb" (4740 lb = 2150.0 kg) */
        }
        attribute grossMass : Real default 4672.0 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Mass, gross: 10300 lb" (10300 lb = 4672.0 kg) */
        }
        part aps : AscentPropulsionEngine;
    }

    part def LunarModule {
        doc /* Apollo Lunar Module (shared definition used by both missions). */
        part descentStage : LmDescentStage;
        part ascentStage : LmAscentStage;
        part agc : ApolloGuidanceComputer;
        port dockingPort : ~DockingPort;
        satisfy requirement : H55n2ApolloRequirements::SurfaceStayReq;
    }

    abstract part def LunarMission {
        doc /* Abstract lunar mission: shared Saturn V, CSM and LM definitions and their wiring. */
        part saturnV : SaturnV;
        part csm : CommandServiceModule;
        part lm : LunarModule;
        interface saturnVToCsm : StageInterfaceLink connect saturnV.payloadPort to csm.launchPort;
        interface csmToLmDocking : DockingLink connect csm.dockingPort to lm.dockingPort;
    }

    part def Apollo11Mission :> LunarMission {
        doc /* Apollo 11 mission: specializes the shared lunar mission and adds its landing facts. */
        attribute landingPropellantRemaining : Real default 98.0 [kg] {
            doc /* Source: Apollo 11 › Mission › Landing (line 171): "with 216 lb of usable fuel remaining" (216 lb = 98.0 kg) */
        }
        attribute surfaceEvaDuration : Real default 9000.0 [s] {
            doc /* Source: Apollo 11 (line 3): "they spent around two and a half hours walking on the surface" (2.5 h = 9000 s) */
        }
        attribute lunarSamplesMass : Real default 21.5 [kg] {
            doc /* Source: Apollo 11 (line 3): "collecting 21.5 kg (47.5 lb) of lunar material" */
        }
    }

    part def Apollo13Mission :> LunarMission {
        doc /* Apollo 13 mission: specializes the shared lunar mission and adds the oxygen tank failure facts. */
        attribute oxygenTanksVented : Real default 2.0 {
            doc /* Source: Apollo 13 (line 9): "vented the contents of both of the SM's oxygen tanks to space" */
        }
        attribute lifeboatCrew : Real default 3.0 {
            doc /* Source: Apollo 13 (line 9): "so it could support three men for four days" */
        }
        attribute lifeboatDuration : Real default 345600.0 [s] {
            doc /* Source: Apollo 13 (line 9): "so it could support three men for four days" (4 days = 345600 s) */
        }
        attribute returnDpsBurnDuration : Real default 34.23 [s] {
            doc /* Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 111): "At 61:29:43.49 the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory." */
        }
    }
}

package H55n2ApolloContext {
    doc /* STEP 4 of 4 — Layer 4 (`H55n2ApolloContext`): the single top-level context composing the two missions. */
    private import H55n2ApolloTypes::*;
    private import H55n2ApolloSubsystems::*;

    part def H55n2ApolloSystem {
        doc /* Top-level system context: the Apollo 11 and Apollo 13 missions. */
        part apollo11 : Apollo11Mission;
        part apollo13 : Apollo13Mission;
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
