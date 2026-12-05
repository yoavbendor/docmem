Modeled the Apollo 11 and Apollo 13 missions in src/lib.rs. cargo test rc=0: 3 tests pass, OMG audit 0 errors and 0 warnings, lint clean, rsysdsl check passes.

Structure: an abstract ApolloMission part holds the shared SaturnV, CommandServiceModule and LunarModule usages. Apollo11Mission and Apollo13Mission specialize it.
- SaturnV: SIcStage (5 F-1 via count, one F1Engine usage), SIiStage (5 J-2), SIvbStage (1 J-2), InstrumentUnit.
- CommandServiceModule: CommandModule (with AGC), ServiceModule (3 fuel cells at 1.4 kW, 2 LOX tanks, SpsEngine).
- LunarModule: DescentPropulsionSystem, AscentStage, AGC, crew count 2.
- Apollo13Mission: O2 tank loss (2 tanks) and 130-minute depletion (7800 s).
- Apollo11Mission: 216 lb usable propellant at landing (97.98 kg).
- Context H55b2ApolloSystem composes both missions.

Requirements: APOLLO-REQ-001 (DPS max thrust 45038.2 N, satisfied by DescentPropulsionSystem) and APOLLO-REQ-002 (LM hover time, no numeric limit in the source, so tbd_value; satisfied by LunarModule).

Every attribute has a Source line with section path and line number. Non-SI values are converted and the original noted. Apollo 1, 8, 10, 12, 14-17 are not referenced.

Gaps:
- No interface spec was verified, so the placeholder ports and interfaces were removed and no connections are modeled. The types package is empty.
- The Command Module has no numeric attributes in the KB reads.
- The Instrument Unit has no numeric data.
- LM mass figures were omitted because the source places them ambiguously.
