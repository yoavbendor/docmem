
=== MODELING AGENT FINISHED ===
Modeled Apollo 11 and Apollo 13 (only) in src/lib.rs; cargo test rc=0, audit and lint clean, emitted to target/h55c1_apollo.sysml.

Structure (19 parts): abstract RocketStage (SaturnV's S-IC, S-II, S-IVB specialize it via redefines); SaturnV composes SICStage, SIIStage, SIVBStage, InstrumentUnit; F1Engine and J2Engine reused; abstract PropulsionEngine (ServicePropulsionEngine, DescentPropulsionSystem specialize it); CommandModule and LunarModule each use the shared ApolloGuidanceComputer; ServiceModule (fuel cells, two O2 tanks, delta-v, SPS); DescentStage and AscentStage under LunarModule; abstract MissionBase composes SaturnV, CommandModule, ServiceModule, LunarModule with PowerLink (service module to command module) and DockingLink (LM to CM) connections; Apollo11Mission and Apollo13Mission specialize it; H55c1ApolloSystem is the single context.

Requirements (sourced, with rationale quotes): APOLLO-REQ-DPS-001 (50000 ft pericynthion = 15240 m, from "Descent propulsion system › Requirements") and APOLLO-REQ-LM-001 (48 h surface stay = 172800 s, from the LM ascent stage section). Both are satisfied by their realizing parts.

TBDs (tbd_value, no invented numbers): S-IVB thrust and dry mass, stage/engine base values (parent placeholders later redefined), and the LM–CM docking latch load.

Units: imperial sources converted to SI and the original values noted in the /// Source lines. Every attribute has a Source line, quoted from the verified read passages.

Known weak spots to review:
- Apollo13Mission.oxygen_tank_failure_count = 2.0 is a dimensionless count of the SM oxygen tanks vented. Its Source quote is about the explosion timing, not the count, so the provenance is weaker than the other attributes. Consider replacing it with a documented note or a tbd.
- The DPS requirement uses a `<=` constraint against the design pericynthion; this reads the source as a design limit, not a verified performance requirement.
- Apollo 11 crew of three is cited from the Apollo 13 page's background sentence, not a direct Apollo 11 crew passage.
- Mission-level ports and the LM docking-port source ("overhead hatch and docking port") are on the LM ascent stage; the CM-side docking port is the modeller's pairing, not directly stated in the read passages.
