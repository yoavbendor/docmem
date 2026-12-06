package H55s2ApolloTypes {
    doc /* Layer 1 (`H55s2ApolloTypes`): ports and interfaces shared by the Apollo 11 and Apollo 13 spacecraft. */
    private import ScalarValues::*;
    private import SI::*;

    item def VhfChannel {
        doc /*
            Communication channel payload carried over the lunar module to command module VHF link.
            The antenna count is a multiplicity on the ascent stage (`vhf_antenna`), not an attribute here.
        */
    }

    port def VhfPort {
        doc /* Directed VHF output port of the lunar module. */
        out item channel : VhfChannel;
    }

    interface def VhfLink {
        doc /* Typed VHF interface between the lunar module and the command module. */
        end source : VhfPort;
        end sink : ~VhfPort;
    }
}

package H55s2ApolloRequirements {
    doc /* Layer 2 (`H55s2ApolloRequirements`): requirements with explicit document provenance. */
    private import ModelingMetadata::*;
    private import ScalarValues::*;
    private import SI::*;

    requirement def <'A1113-REQ-001'> DescentOrbitReq {
        doc /* Descent orbit: the descent stage must bring pericynthion to within the stated limit. */
        @Rationale {
            text = "Source: Descent propulsion system › Requirements (line 7): \"an elliptical descent orbit with a pericynthion of 50000 ft\"";
        }
        attribute maxPericynthion : Real default 15240.0 [m] {
            doc /* Source: Descent propulsion system › Requirements (line 7): "pericynthion of 50000 ft" (50000 ft = 15240 m) */
        }
        attribute measuredPericynthion : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredPericynthion <= maxPericynthion }
    }

    requirement def <'A1113-REQ-002'> FuelCellMissionRuleReq {
        doc /* Mission rule: all fuel cells operational before entering lunar orbit. */
        @Rationale {
            text = "Source: Apollo 13 › Flight of Apollo 13 › Accident (line 105): \"Mission rules forbade entering lunar orbit unless all fuel cells were operational.\"";
        }
        attribute requiredFuelCells : Real default 3.0 {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Electrical system: three 1.4 kW 30 V DC fuel cells" */
        }
        attribute operationalFuelCells : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { requiredFuelCells <= operationalFuelCells }
    }

    requirement def <'A1113-REQ-003'> DpsThrottleRangeReq {
        doc /* Throttle range: the descent engine is throttleable up to 60% of full thrust. */
        @Rationale {
            text = "Source: Apollo Lunar Module › Specifications › Descent stage (line 149): \"throttleable between 10% and 60% of full thrust\"";
        }
        attribute maxThrottle : Real default 0.60 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" */
        }
        attribute measuredMaxThrottle : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredMaxThrottle <= maxThrottle }
    }

    requirement def <'A1113-REQ-004'> HoverTimeReq {
        doc /* Hover time: the commander has enough propellant to hover for up to a stated time. */
        @Rationale {
            text = "Source: Apollo Lunar Module (line 3): \"who had enough propellant to hover for up to two minutes\"";
        }
        attribute maxHoverTime : Real default 120.0 [s] {
            doc /* Source: Apollo Lunar Module (line 3): "who had enough propellant to hover for up to two minutes" (two minutes = 120 s) */
        }
        attribute measuredHoverTime : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredHoverTime <= maxHoverTime }
    }

    requirement def <'A1113-REQ-005'> SurfaceStayReq {
        doc /* Surface stay: consumables are stored for a stated lunar surface stay. */
        @Rationale {
            text = "Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): \"a lunar surface stay of 48 hours initially\"";
        }
        attribute maxSurfaceStay : Real default 172800.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "a lunar surface stay of 48 hours initially" (48 hours = 172800 s) */
        }
        attribute measuredSurfaceStay : Real {
            doc /* [evidence] measured value supplied by a verification case; any model value is a placeholder, not evidence */
        }
        require constraint { measuredSurfaceStay <= maxSurfaceStay }
    }
}

package H55s2ApolloSubsystems {
    doc /* Layer 3 (`H55s2ApolloSubsystems`): reusable spacecraft blueprints (`part def`). */
    private import ScalarValues::*;
    private import H55s2ApolloTypes::*;
    private import SI::*;

    part def DescentPropulsionEngine {
        doc /* Descent propulsion engine (DPS) of the lunar module descent stage (TRW LM descent engine). */
        attribute thrust : Real default 45038.0 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS thrust: 10,125 lbf" (10125 lbf = 45038 N) */
        }
        attribute isp : Real default 311.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS specific impulse: 311 s" */
        }
        attribute throttleMin : Real default 0.10 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" */
        }
        attribute throttleMax : Real default 0.60 {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "throttleable between 10% and 60% of full thrust" */
        }
        satisfy requirement : H55s2ApolloRequirements::DpsThrottleRangeReq;
    }

    part def DescentStage {
        doc /* Descent stage: powered descent and landing. */
        attribute massWithPropellant : Real default 10334.0 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "Mass including propellant: 22,783 lb" (22783 lb = 10334 kg) */
        }
        attribute dpsPropellantMass : Real default 8165.0 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Descent stage (line 149): "DPS propellant mass: 18,000 lb" (18000 lb = 8165 kg) */
        }
        part dps : DescentPropulsionEngine;
        satisfy requirement : H55s2ApolloRequirements::DescentOrbitReq;
        satisfy requirement : H55s2ApolloRequirements::HoverTimeReq;
    }

    part def AscentPropulsionEngine {
        doc /* Ascent propulsion engine (APS) of the lunar module ascent stage (Bell Aerospace LM Ascent Engine). */
        attribute thrust : Real default 15569.0 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "APS thrust: 3,500 lbf" (3500 lbf = 15569 N) */
        }
        attribute isp : Real default 311.0 [s] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "APS specific impulse: 311 isp" */
        }
    }

    part def RcsThruster {
        doc /* Reaction control thruster of the lunar module ascent stage. */
        attribute thrust : Real default 445.0 [N] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "RCS thrusters: Sixteen × 100 lbf in four quads" (100 lbf = 445 N) */
        }
    }

    part def VhfAntenna {
        doc /* VHF antenna of the lunar module ascent stage communications system. */
    }

    part def AscentStage {
        doc /* Ascent stage: crew cabin and return to lunar orbit. */
        attribute crewCount : Real default 2.0 {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "Crew: 2" */
        }
        attribute dryMass : Real default 2150.0 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "Mass, dry: 4740 lb" (4740 lb = 2150 kg) */
        }
        attribute grossMass : Real default 4672.0 [kg] {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "Mass, gross: 10300 lb" (10300 lb = 4672 kg) */
        }
        part aps : AscentPropulsionEngine;
        part rcsThruster[16] : RcsThruster;
        part vhfAntenna[2] : VhfAntenna {
            doc /* Source: Apollo Lunar Module › Specifications › Ascent stage (line 87): "a very high frequency (VHF) communications system with two antennas" */
        }
        satisfy requirement : H55s2ApolloRequirements::SurfaceStayReq;
    }

    abstract part def LunarModule {
        doc /* Lunar module (abstract class shared by every LM unit). */
        part descentStage : DescentStage;
        part ascentStage : AscentStage;
    }

    part def LmEagle :> LunarModule {
        doc /* LM-5 Eagle (Apollo 11 lunar module). */
        port vhf : VhfPort;
    }

    part def LmAquarius :> LunarModule {
        doc /* LM-7 Aquarius (Apollo 13 lunar module). */
        port vhf : VhfPort;
    }

    part def FuelCell {
        doc /* Fuel cell of the service module electrical power system. */
        attribute ratedPower : Real default 1400.0 [W] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" (1.4 kW = 1400 W) */
        }
        attribute dcVoltage : Real default 30.0 [V] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "three 1.4 kW 30 V DC fuel cells" */
        }
    }

    part def ServicePropulsionEngine {
        doc /* Service propulsion engine (SPS) of the service module (AJ10-137). */
        attribute thrust : Real default 91189.0 [N] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "SPS engine thrust: 20500 lbf" (20500 lbf = 91189 N) */
        }
        attribute isp : Real default 314.0 [s] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "SPS Isp: 314 s" */
        }
    }

    abstract part def CommandServiceModule {
        doc /* Command and service module (abstract class shared by every CSM unit). */
        attribute mass : Real default 24521.0 [kg] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Mass: 54060 lb" (54060 lb = 24521 kg) */
        }
        attribute length : Real default 7.559 [m] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Length: 24.8 ft" (24.8 ft = 7.559 m) */
        }
        attribute diameter : Real default 3.901 [m] {
            doc /* Source: Apollo command and service module › Development history › Specifications (line 257): "Diameter: 12.8 ft" (12.8 ft = 3.901 m) */
        }
        part fuelCell[3] : FuelCell;
        part sps : ServicePropulsionEngine;
        satisfy requirement : H55s2ApolloRequirements::FuelCellMissionRuleReq;
    }

    part def CsmColumbia :> CommandServiceModule {
        doc /* CSM-107 Columbia (Apollo 11 command and service module). */
        port vhf : ~VhfPort;
    }

    part def CsmOdyssey :> CommandServiceModule {
        doc /* CSM-109 Odyssey (Apollo 13 command and service module). */
        port vhf : ~VhfPort;
    }
}

package H55s2ApolloContext {
    doc /* Layer 4 (`H55s2ApolloContext`): the single top-level context composing the Apollo 11 and 13 units. */
    private import H55s2ApolloTypes::*;
    private import H55s2ApolloSubsystems::*;

    part def H55s2ApolloSystem {
        doc /* Top-level Apollo 11 and 13 product line context. */
        part csm107 : CsmColumbia;
        part lm5 : LmEagle;
        part csm109 : CsmOdyssey;
        part lm7 : LmAquarius;
        interface lm5ToColumbia : VhfLink connect lm5.vhf to csm107.vhf;
        interface lm7ToOdyssey : VhfLink connect lm7.vhf to csm109.vhf;
    }
}
