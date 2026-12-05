Built the GemmaApollo model for Apollo 11 and Apollo 13 hardware. cargo test returns rc=0: 4 tests pass, with 0 audit warnings/errors and 0 lint findings.

Parts (9 children of ApolloSystem context): SIcStage (5 F-1, 4 holddown points), SIiStage (5 J-2), SIvbStage (1 J-2, 1,000,850 N, dry 15,241 kg, gross 120,474 kg, with cmd_in/status_out ports), InstrumentUnit (cmd_out/status_in ports), CommandModule (heat shield 1,361 kg), ServiceModule (SM 3.912 m x 4.521 m; SPS 91,189 N, Isp 314 s, delta-v 2,804 m/s; 3 fuel cells at 1,400 W; 2 LOX and 2 LH2 tanks), LmDescentStage (DPS 45,038 N, Isp 311 s, delta-v 2,469 m/s, 4 batteries, 10.334 t), LmAscentStage (APS 15,569 N, Isp 311 s, delta-v 2,219 m/s, 16 RCS thrusters, 2 crew), ApolloGuidanceComputer (cycle time TBD).

Connections: Instrument Unit to S-IVB command link and status link (the IU attaches to the S-IVB forward skirt, per the S-IVB source).

Requirements: APOLLO-REQ-001 (S-IVB thrust limit, 1,000,850 N), APOLLO-REQ-002 (DPS thrust limit, 45,038 N), APOLLO-REQ-003 (AGC cycle time, TBD because no limit is in the KB). Each limit is a source spec value used as the design limit; measured values are evidence without defaults.

Gaps and choices:
- The AGC has no numeric data in the KB (only manufacturer and guidance-system facts), so its cycle time is a TBD.
- The 400 Ah auxiliary battery and the third oxygen tank are excluded from the Apollo 11/13 configuration (the battery was added later; the third tank came after Apollo 13). The third tank is mentioned only in a doc comment.
- The ApolloStage abstract parent was dropped because the audit rejected it; with only 2 interfaces the abstract-parent rule did not apply.
- Stage-level thrust, S-IC/S-II stage mass, and the CM crew size were not in the verified passages, so they are not modeled.
- Battery count of 4 comes from the descent-stage spec; its capacity and mass are not modeled (415 Ah is not an SI unit).
