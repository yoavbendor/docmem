Built the api_apollo model (Apollo 11 and Apollo 13 shared hardware only) in /home/user/work/models/api_apollo/src/lib.rs. cargo test returns rc=0: 4/4 tests pass, OMG audit has 0 errors and 0 warnings, and lint is clean.

Structure (about 20 parts):
- Types: abstract ApolloChannel interface; PowerLink, CommandLink and PropellantLink interfaces specializing it; power, command and propellant ports and items.
- Requirements: AP-REQ-LM-001 (descent pericynthion <= 15240 m, from 50000 ft, evidence measured) and AP-REQ-AGC-001 (program-alarm limit left as tbd_value).
- Saturn V: S-IC (5 F-1, 33.36 MN sea-level, 150 s, 2213985 kg fueled), S-II (5 J-2, 4.45 MN vacuum, 395 s), S-IVB (1 J-2, 150 s), instrument unit (tbd), with abstract LaunchStage parent.
- CSM: CM with the CM AGC; service module with SPS (91.19 kN, 314 s, 18411 kg propellant), EPS (3 fuel cells, 1.4 kW each, 30 V) and reactant tanks (2 O2 at 147.9 kg, 2 H2 at 13.2 kg).
- LM: descent stage with DPS (45.04 kN, 311 s, 8165 kg propellant), ascent stage with APS (15.57 kN, 311 s, 2353 kg propellant, 2 crew, 16 RCS thrusters) and the LM AGC. Abstract PropulsionUnit parent for SPS, DPS and APS.
- AGC: Block II IC count 2800 and 16-bit word, satisfying AP-REQ-AGC-001.
- Context: ApiApolloSystem composing saturn_v, csm and lm.

Gaps and notes:
- The per-engine J-2 thrust is a tbd_value because the sources give only stage totals.
- The instrument unit is an open tbd.
- The AGC alarm limit is a tbd_value.
- The DPS throttle range conflicts between sources (1050–10125 lbf versus 10–60% of full thrust), so I did not model a minimum thrust.
- The pericynthion requirement treats the 50000 ft design value as an upper bound; this is an interpretation.
- The model has no context-level connect statements. Cross-vehicle links were not stated in the verified sources, so the interfaces are defined but unused.
- Unit conversions from lbf, lb and ft/s are noted in the doc comments. Only Apollo 11 and Apollo 13 facts were used, and no excluded variants are mentioned.
- Attribute values are plain defaults on the concrete parts. Abstract parents carry no attributes, since shared attributes caused OMG audit redefinition errors.
