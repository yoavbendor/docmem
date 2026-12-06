package H55s1ApolloTypes {
    doc /* STEP 1 of 4 — Layer 1 (`H55s1ApolloTypes`): payloads, ports and interfaces shared by every subsystem. */
    private import ScalarValues::*;
    private import SI::*;

    item def PowerFeed {
        doc /* Electrical power delivered from the service module fuel cells to the command module. */
        attribute voltage : Real default 30.0 [V] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" */
        }
    }

    item def LifeSupportFeed {
        doc /* Oxygen and water delivered from the service module to the command module. */
        attribute consumableMass : Real {
            @TbdMetadata::TBD {
                category = "value";
                reason = "no single consumable mass is stated for this interface; per-tank masses are on OxygenTank";
                resolveBy = "detailed";
            }
        }
    }

    port def PowerPort {
        doc /* Directed electrical output port. */
        out item feed : PowerFeed;
    }

    port def LifeSupportPort {
        doc /* Directed oxygen and water output port. */
        out item feed : LifeSupportFeed;
    }

    interface def PowerLink {
        doc /* Typed interface carrying electrical power. */
        end source : PowerPort;
        end sink : ~PowerPort;
    }

    interface def LifeSupportLink {
        doc /* Typed interface carrying oxygen and water. */
        end source : LifeSupportPort;
        end sink : ~LifeSupportPort;
    }
}

package H55s1ApolloRequirements {
    doc /* STEP 2 of 4 — Layer 2 (`H55s1ApolloRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'H55S1-REQ-001'> LunarSurfaceStayReq {
        doc /* LM consumables (battery, water, oxygen) stored for an initial lunar surface stay. */
        @Rationale {
            text = "Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): \"Electrical storage batteries, cooling water, and breathing oxygen were stored in amounts sufficient for a lunar surface stay of 48 hours initially\"";
        }
        attribute requiredStay : Real default 172800.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "48 hours initially" (48 h = 172800 s) */
        }
        attribute providedStay : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { requiredStay <= providedStay }
    }

    requirement def <'H55S1-REQ-002'> LunarOrbitFuelCellReq {
        doc /* Mission rule for entering lunar orbit with the service module fuel cells. */
        @Rationale {
            text = "Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"";
        }
        attribute requiredFuelCells : Real default 3.0 {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" ("all fuel cells" = all three) */
        }
        attribute operationalFuelCells : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { requiredFuelCells <= operationalFuelCells }
    }

    requirement def <'H55S1-REQ-003'> DpsMaxThrottleReq {
        doc /* Upper limit of the descent engine throttle range. */
        @Rationale {
            text = "Source: Apollo Lunar Module › Specifications › Descent stage (line 161): \"throttleable between 10% and 60% of full thrust\"";
        }
        attribute maxThrottle : Real default 0.60 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "throttleable between 10% and 60% of full thrust" (60% = 0.60) */
        }
        attribute throttleSetting : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { throttleSetting <= maxThrottle }
    }

    requirement def <'H55S1-REQ-004'> DpsMinThrottleReq {
        doc /* Lower limit of the descent engine throttle range. */
        @Rationale {
            text = "Source: Apollo Lunar Module › Specifications › Descent stage (line 161): \"throttleable between 10% and 60% of full thrust\"";
        }
        attribute minThrottle : Real default 0.10 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "throttleable between 10% and 60% of full thrust" (10% = 0.10) */
        }
        attribute throttleSetting : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { minThrottle <= throttleSetting }
    }

    requirement def <'H55S1-REQ-005'> OxygenTankFractionReq {
        doc /* Oxygen tank operating limit: no operation below 50% tank capacity. */
        @Rationale {
            text = "Source: Apollo command and service module › Development history › Electrical power system (line 237): \"a third oxygen tank was added to obviate operation below 50% tank capacity\"";
        }
        attribute minTankFraction : Real default 0.50 {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "obviate operation below 50% tank capacity" (50% = 0.50) */
        }
        attribute tankFraction : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { minTankFraction <= tankFraction }
    }
}

package H55s1ApolloSubsystems {
    doc /* STEP 3 of 4 — Layer 3 (`H55s1ApolloSubsystems`): reusable subsystem blueprints, units and spacecraft. */
    private import ScalarValues::*;
    private import H55s1ApolloTypes::*;
    private import SI::*;

    part def FuelCell {
        doc /* Service module fuel cell (electrical power generator). Mass converted from 245 lb. */
        attribute ratedPower : Real default 1400.0 [W] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" */
        }
        attribute outputVoltage : Real default 30.0 [V] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" */
        }
        attribute mass : Real default 111.13 [kg] {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "weighing 245 lb" (245 lb = 111.13 kg) */
        }
    }

    part def OxygenTank {
        doc /* Service module cryogenic oxygen tank. Diameter converted from 26 in; mass from 326 lb. */
        attribute diameter : Real default 0.6604 [m] {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "two spherical 26 in diameter tanks" (26 in = 0.6604 m) */
        }
        attribute liquidOxygenMass : Real default 147.87 [kg] {
            doc /* Source: Apollo command and service module › Development history › Electrical power system (line 237): "each holding 326 lb of liquid oxygen" (326 lb = 147.87 kg) */
        }
    }

    part def LmBattery {
        doc /* Lunar module silver-zinc battery. Capacity 296 Ah = 1065600 A*s (1 Ah = 3600 A*s). */
        attribute capacity : Real default 1065600.0 [A*s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "296 ampere hour Silver-zinc batteries" */
        }
        attribute mass : Real default 56.70 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "125 lb each" (125 lb = 56.70 kg) */
        }
    }

    part def DescentStage {
        doc /* Lunar module descent stage (descent engine and propellant). */
        attribute dpsThrust : Real default 45038.2 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS thrust: 10,125 lbf" (10125 lbf = 45038.2 N) */
        }
        attribute dpsIsp : Real default 311.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS specific impulse: 311 s" */
        }
        attribute dpsDeltaV : Real default 2468.88 [m/s] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS delta-V: 8,100 ft/s" (8100 ft/s = 2468.88 m/s) */
        }
        attribute dpsPropellantMass : Real default 8164.66 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "DPS propellant mass: 18,000 lb" (18000 lb = 8164.66 kg) */
        }
        attribute massWithPropellant : Real default 10334.20 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 161): "Mass including propellant: 22,783 lb" (22783 lb = 10334.20 kg) */
        }
        satisfy requirement : H55s1ApolloRequirements::DpsMaxThrottleReq;
        satisfy requirement : H55s1ApolloRequirements::DpsMinThrottleReq;
    }

    part def AscentStage {
        doc /* Lunar module ascent stage (ascent engine, crew cabin and batteries). */
        attribute apsThrust : Real default 15568.8 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS thrust: 3,500 lbf" (3500 lbf = 15568.8 N) */
        }
        attribute apsIsp : Real default 311.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS specific impulse: 311 isp" */
        }
        attribute apsDeltaV : Real default 2218.94 [m/s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS delta-V: 7,280 ft/s" (7280 ft/s = 2218.94 m/s) */
        }
        attribute apsPropellantMass : Real default 2352.78 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "APS propellant mass: 5,187 lb" (5187 lb = 2352.78 kg) */
        }
        part batteries[2] : LmBattery;
    }

    abstract part def CommandModule {
        doc /* Command module (crew compartment and heat shield). Abstract base for the CM units. */
        attribute crew : Real default 3.0 {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 141): "Crew: 3" */
        }
        attribute mass : Real default 5556.51 [kg] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 141): "Mass: 12250 lb" (12250 lb = 5556.51 kg) */
        }
        attribute length : Real default 3.4747 [m] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 141): "Length: 11.4 ft" (11.4 ft = 3.4747 m) */
        }
        attribute diameter : Real default 3.9014 [m] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 141): "Diameter: 12.8 ft" (12.8 ft = 3.9014 m) */
        }
    }

    abstract part def ServiceModule {
        doc /* Service module (propulsion, fuel cells, oxygen). Abstract base for the SM units. */
        attribute spsThrust : Real default 91188.5 [N] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91188.5 N) */
        }
        attribute spsIsp : Real default 314.0 [s] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s" */
        }
        attribute spsEngineMass : Real default 2993.71 [kg] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Service Propulsion (SPS) engine mass: 6600 lb" (6600 lb = 2993.71 kg) */
        }
        attribute csmDeltaV : Real default 2804.16 [m/s] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Spacecraft delta-v: 9200 ft/s" (9200 ft/s = 2804.16 m/s) */
        }
        part fuelCells[3] : FuelCell;
        part oxygenTanks[2] : OxygenTank;
        satisfy requirement : H55s1ApolloRequirements::LunarOrbitFuelCellReq;
        satisfy requirement : H55s1ApolloRequirements::OxygenTankFractionReq;
    }

    abstract part def LunarModule {
        doc /* Lunar module (descent and ascent stages). Abstract base for the LM units. */
        attribute crew : Real default 2.0 {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Crew: 2" */
        }
        attribute dryMass : Real default 2150.03 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Mass, dry: 4740 lb" (4740 lb = 2150.03 kg) */
        }
        attribute grossMass : Real default 4672.00 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 95): "Mass, gross: 10300 lb" (10300 lb = 4672.00 kg) */
        }
        part descentStage : DescentStage;
        part ascentStage : AscentStage;
        satisfy requirement : H55s1ApolloRequirements::LunarSurfaceStayReq;
    }

    part def CommandModuleColumbia :> CommandModule {
        doc /* Command module of CSM-107 Columbia (Apollo 11). */
        port powerIn : ~PowerPort;
        port lifeIn : ~LifeSupportPort;
    }

    part def ServiceModuleColumbia :> ServiceModule {
        doc /* Service module of CSM-107 Columbia (Apollo 11). */
        port powerOut : PowerPort;
        port lifeOut : LifeSupportPort;
    }

    part def LunarModuleEagle :> LunarModule {
        doc /* Lunar module LM-5 Eagle (Apollo 11). */
    }

    part def CommandModuleOdyssey :> CommandModule {
        doc /* Command module of CSM-109 Odyssey (Apollo 13). */
        port powerIn : ~PowerPort;
        port lifeIn : ~LifeSupportPort;
    }

    part def ServiceModuleOdyssey :> ServiceModule {
        doc /* Service module of CSM-109 Odyssey (Apollo 13). */
        port powerOut : PowerPort;
        port lifeOut : LifeSupportPort;
    }

    part def LunarModuleAquarius :> LunarModule {
        doc /* Lunar module LM-7 Aquarius (Apollo 13). */
    }

    part def Apollo11Spacecraft {
        doc /* Apollo 11 spacecraft: CSM-107 Columbia plus LM-5 Eagle. */
        part commandModule : CommandModuleColumbia;
        part serviceModule : ServiceModuleColumbia;
        part lunarModule : LunarModuleEagle;
        interface a11Power : PowerLink connect serviceModule.powerOut to commandModule.powerIn;
        interface a11LifeSupport : LifeSupportLink connect serviceModule.lifeOut to commandModule.lifeIn;
    }

    part def Apollo13Spacecraft {
        doc /* Apollo 13 spacecraft: CSM-109 Odyssey plus LM-7 Aquarius. */
        part commandModule : CommandModuleOdyssey;
        part serviceModule : ServiceModuleOdyssey;
        part lunarModule : LunarModuleAquarius;
        interface a13Power : PowerLink connect serviceModule.powerOut to commandModule.powerIn;
        interface a13LifeSupport : LifeSupportLink connect serviceModule.lifeOut to commandModule.lifeIn;
    }
}

package H55s1ApolloContext {
    doc /* STEP 4 of 4 — Layer 4 (`H55s1ApolloContext`): the single top-level context composing the missions. */
    private import H55s1ApolloTypes::*;
    private import H55s1ApolloSubsystems::*;

    part def H55s1ApolloSystem {
        doc /* Top-level Apollo 11 and Apollo 13 product line context. */
        part apollo11 : Apollo11Spacecraft;
        part apollo13 : Apollo13Spacecraft;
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
