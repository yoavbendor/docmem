package H55n1ApolloTypes {
    doc /* STEP 1 of 4 — Layer 1 (`H55n1ApolloTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    item def PowerFlow {
        doc /* Electrical power carried across the service-module-to-command-module interface. */
        attribute voltage : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "CSM bus voltage is not stated in the read sources";
                resolveBy = "detailed";
            }
        }
    }

    port def PowerPort {
        doc /* Directed electrical power output port (connect to `Conjugated<PowerPort>`). */
        out item power : PowerFlow;
    }

    interface def PowerLink {
        doc /* Typed interface carrying electrical power from the service module to the command module. */
        end source : PowerPort;
        end sink : ~PowerPort;
    }
}

package H55n1ApolloRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`H55n1ApolloRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'REQ-H55-001'> FuelCellsOperationalReq {
        doc /* Mission rules: all fuel cells must be operational before entering lunar orbit. */
        @Rationale {
            text = "Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"";
        }
        attribute requiredFuelCells : Real default 3.0 {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "Electrical power was produced by three fuel cells" */
        }
        attribute fuelCellsOperational : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { fuelCellsOperational >= requiredFuelCells }
    }

    requirement def <'REQ-H55-002'> DpsThrottleReq {
        doc /* DPS throttle lower bound stated in the descent stage specification. */
        @Rationale {
            text = "Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"throttleable between 10% and 60% of full thrust\"";
        }
        attribute minThrottleLimit : Real default 0.10 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" */
        }
        attribute measuredMinThrottle : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        attribute maxThrottleLimit : Real default 0.60 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" */
        }
        attribute measuredMaxThrottle : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredMinThrottle <= minThrottleLimit }
        require constraint { measuredMaxThrottle >= maxThrottleLimit }
    }
}

package H55n1ApolloSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`H55n1ApolloSubsystems`): reusable hardware and mission blueprints. */
    private import ScalarValues::*;
    private import H55n1ApolloTypes::*;
    private import H55n1ApolloRequirements::*;
    private import SI::*;

    part def F1Engine {
        doc /* Rocketdyne F-1 engine (S-IC). */
        attribute thrust : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "per-engine thrust for Apollo 11/13 is not stated in the read sources (only an Apollo 15 figure exists)";
                resolveBy = "detailed";
            }
        }
    }

    part def J2Engine {
        doc /* Rocketdyne J-2 engine (S-II, S-IVB). */
        attribute thrust : Real default 1033100.0 [N] {
            doc /* Source: Rocketdyne J-2 (line 3): "each engine producing 1033.1 kN of thrust in vacuum" */
        }
    }

    part def SIcStage {
        doc /* S-IC first stage. */
        attribute thrustSeaLevel : Real default 33361662.0 [N] {
            doc /* Source: Saturn V › Specifications (line 63): "It provided 7,500,000 lbf of thrust at sea level." (7,500,000 lbf = 33361662 N) */
        }
        attribute dryMass : Real default 137438.9 [kg] {
            doc /* Source: Saturn V › Specifications (line 63): "The S-IC had a dry mass of about 303000 lbs." (303000 lb = 137438.9 kg) */
        }
        attribute burnTime : Real default 150.0 [s] {
            doc /* Source: Saturn V › Specifications (line 63): "The S-IC had a burn time of approximately 150 seconds." */
        }
        part f1Engines[5] : F1Engine;
    }

    part def SIIStage {
        doc /* S-II second stage. */
        attribute thrustVacuum : Real default 4448222.0 [N] {
            doc /* Source: Saturn V › Specifications › S-II second stage (line 87): "accelerated the Saturn V through the upper atmosphere with 1000000 lbf of thrust in a vacuum" (1000000 lbf = 4448222 N) */
        }
        attribute dryMass : Real default 43091.3 [kg] {
            doc /* Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a dry mass of about 95000 lbs" (95000 lb = 43091.3 kg) */
        }
        attribute burnTime : Real default 395.0 [s] {
            doc /* Source: Saturn V › Specifications › S-II second stage (line 87): "The S-II had a burn time of 395 seconds." */
        }
        part j2Engines[5] : J2Engine;
    }

    part def SIVBStage {
        doc /* S-IVB third stage (single J-2, restartable for trans-lunar injection). */
        attribute burnTime : Real default 150.0 [s] {
            doc /* Source: Saturn V › Mission profile › S-IVB sequence (line 171): "The third stage burned for about 2.5 minutes until first cutoff" (2.5 min = 150 s) */
        }
        part j2Engine : J2Engine;
    }

    part def InstrumentUnit {
        doc /* Saturn V instrument unit (hosts the LVDC). */
    }

    part def SaturnV {
        doc /* Saturn V launch vehicle (reused by every mission). */
        attribute lunarPayloadMass : Real default 43500.0 [kg] {
            doc /* Source: Saturn V › Specifications (line 63): "could send about 43500 kg to the Moon" */
        }
        part instrumentUnit : InstrumentUnit;
        part sIc : SIcStage;
        part sIi : SIIStage;
        part sIvb : SIVBStage;
    }

    part def AgcComputer {
        doc /* Apollo guidance computer (AGC), installed in the CM and the LM. */
        attribute wordLength : Real default 16.0 {
            doc /* Source: Apollo Guidance Computer (line 3): "The AGC has a 16-bit word length" */
        }
        attribute erasableMemoryWords : Real default 2048.0 {
            doc /* Source: Apollo Guidance Computer (line 3): "The Block II computer had 2,048 words of erasable magnetic-core memory" */
        }
        attribute ropeMemoryWords : Real default 36864.0 {
            doc /* Source: Apollo Guidance Computer (line 3): "and 36,864 words of read-only core rope memory" */
        }
        attribute clockFrequency : Real default 2048000.0 [Hz] {
            doc /* Source: Apollo Guidance Computer (line 3): "The AGC timing reference came from a 2.048 MHz crystal clock" (2.048 MHz = 2048000 Hz) */
        }
    }

    part def FuelCell {
        doc /* Fuel cell of the service module electrical power system. */
        attribute mass : Real default 111.1 [kg] {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "each measuring 44 in tall by 22 in in diameter and weighing 245 lb" (245 lb = 111.1 kg) */
        }
    }

    part def OxygenTank {
        doc /* Cryogenic oxygen tank of the service module. */
        attribute oxygenMass : Real default 147.9 [kg] {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks, each holding 326 lb of liquid oxygen" (326 lb = 147.9 kg) */
        }
    }

    part def ServicePropulsionSystem {
        doc /* Service propulsion system (SPS) propellant tanks. */
        attribute oxidizerSumpMass : Real default 6315.4 [kg] {
            doc /* Source: Apollo command and service module › Development history › Construction (line 209): "contained 13923 lb of oxidizer" (13923 lb = 6315.4 kg) */
        }
        attribute oxidizerStorageMass : Real default 5118.3 [kg] {
            doc /* Source: Apollo command and service module › Development history › Construction (line 209): "held 11,284 lb of oxidizer" (11284 lb = 5118.3 kg) */
        }
        attribute fuelSumpMass : Real default 3949.9 [kg] {
            doc /* Source: Apollo command and service module › Development history › Construction (line 209): "held 8708 lb of fuel" (8708 lb = 3949.9 kg) */
        }
        attribute fuelStorageMass : Real default 3201.5 [kg] {
            doc /* Source: Apollo command and service module › Development history › Construction (line 209): "held 7058 lb of fuel" (7058 lb = 3201.5 kg) */
        }
        attribute thrust : Real default 91188.5 [N] {
            doc /* Source: Apollo command and service module › Development history › Service propulsion system (line 221): "to produce 20500 lbf of thrust" (20500 lbf = 91188.5 N) */
        }
    }

    part def ServiceModule {
        doc /* Apollo service module (SM): electrical power, oxygen and service propulsion. */
        part fuelCells[3] : FuelCell;
        part oxygenTanks[2] : OxygenTank;
        part sps : ServicePropulsionSystem;
        port powerOut : PowerPort;
        satisfy requirement : FuelCellsOperationalReq;
    }

    part def CommandModule {
        doc /* Apollo command module (CM). */
        part agc : AgcComputer;
        port powerIn : ~PowerPort;
    }

    part def CommandServiceModule {
        doc /* Command and service module (CSM) pair. */
        part cm : CommandModule;
        part sm : ServiceModule;
        interface smToCmPower : PowerLink connect sm.powerOut to cm.powerIn;
    }

    part def DescentPropulsionSystem {
        doc /* Lunar module descent propulsion system (DPS). */
        attribute thrust : Real default 45038.2 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (10125 lbf = 45038.2 N) */
        }
        attribute minThrottle : Real default 0.10 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" */
        }
        attribute maxThrottle : Real default 0.60 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" */
        }
        attribute propellantMass : Real default 8164.7 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (18000 lb = 8164.7 kg) */
        }
        satisfy requirement : DpsThrottleReq;
    }

    part def DescentStage {
        doc /* LM descent stage: landing propulsion and landing gear. */
        part dps : DescentPropulsionSystem;
    }

    part def AscentStage {
        doc /* LM ascent stage: crew cabin and ascent propulsion. */
        attribute apsThrust : Real default 15568.8 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N) */
        }
        attribute apsPropellantMass : Real default 2352.8 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "APS propellant mass: 5,187 lb" (5187 lb = 2352.8 kg) */
        }
        attribute crewCapacity : Real default 2.0 {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 85): "Crew: 2" */
        }
    }

    part def LunarModule {
        doc /* Apollo Lunar Module (LM). */
        part descentStage : DescentStage;
        part ascentStage : AscentStage;
        part agc : AgcComputer;
    }

    abstract part def ApolloMission {
        doc /* Abstract Apollo mission: the Saturn V, CSM and LM stack shared by every mission. */
        part saturnV : SaturnV;
        part csm : CommandServiceModule;
        part lm : LunarModule;
    }

    part def Apollo11Mission :> ApolloMission {
        doc /* Apollo 11 mission: specializes the shared mission stack. */
        attribute usableFuelAtLanding : Real default 98.0 [kg] {
            doc /* Source: Apollo 11 › Mission › Landing (line 167): "with 216 lb of usable fuel remaining" (216 lb = 98.0 kg) */
        }
    }

    part def Apollo13Mission :> ApolloMission {
        doc /* Apollo 13 mission: specializes the shared mission stack. */
        attribute oxygenTankFailureTime : Real default 201293.0 [s] {
            doc /* Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): "The accident happened at 55:54:53" (mission elapsed time 55 h 54 min 53 s = 201293 s) */
        }
        attribute dpsReturnBurnTime : Real default 34.23 [s] {
            doc /* Source: Apollo 13 › Flight of Apollo 13 › Looping around the Moon (line 113): "the DPS burn of 34.23 seconds took Apollo 13 back to a free return trajectory" */
        }
    }
}

package H55n1ApolloContext {
    doc /* STEP 4 of 4 — Layer 4 (`H55n1ApolloContext`): the single top-level context. */
    private import H55n1ApolloTypes::*;
    private import H55n1ApolloSubsystems::*;

    part def H55n1ApolloSystem {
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
