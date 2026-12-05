# Haiku (local subagent) — Apollo 11/13 rsysdsl model run

(The subagent could not write this file itself; saved from its final report by the orchestrating session.)

## Final status
- cargo test: PASS (2 passed). 0 compiler errors.
- rsysdsl check: PASS (rustc → emit → strict OMG audit → strict lint). Audit 0 errors / 0 warnings / 0 orphan requirements. Lint CLEAN.
- TBD ledger: 9 open (2 value, 7 connection channels).
- Verify iterations: 4 (1: lint duplicate_part_shape ×12; 2: abstract parents added → audit unresolved redefines ×15; 3: redefines must use SysML camelCase names → green; 4: removed unused import).
- docmem calls ≈ 25 (find/read/note only).

## Model
19 concrete parts + 3 abstract (SaturnVElement, SaturnVStage, PropulsionUnit); 3 requirements (REQ-SAT-001 on SicStage, REQ-CSM-001 on ElectricalPowerSystem, REQ-CSM-002 on OxygenTanks); 1 typed interface (PowerLink) + 7 TBD channels.

## Facts (doc › section)
- Saturn V 363 ft, 33 ft, ~140000 kg LEO, ~43500 kg TLI (Saturn V › Specifications); total mass is a range → TBD.
- S-IC 42 m, 7,500,000 lbf SL, five F-1, ~150 s (… › S-IC first stage).
- S-II 81 ft 7 in, 33 ft, dry 95000 lb, full 1037000 lb, 1000000 lbf vac, 395 s.
- S-IVB 58 ft 7 in, 21 ft 8 in, dry 33600 lb, full 265600 lb, one J-2 225000 lbf, burns 165 s / 312 s.
- IU 260 in × 36 in, ~4500 lb.
- F-1 1500000 lbf, expansion 10:1→16:1 (Rocketdyne F-1 › Design).
- J-2 175000–225000 lbf (Rocketdyne J-2 › Engine operation › Flight mainstage operation).
- CSM 24.8 ft, 12.8 ft, 54060 lb; SPS 20500 lbf, Isp 314 s, Δv 9200 ft/s; SPS engine 6600 lb, propellant 40590 lb.
- Fuel cells ×3, 245 lb, 44 in, 1.4 kW, 30 V DC; O2 tanks ×2, 26 in, 326 lb LOX.
- Apollo 13 accident rule: "Mission rules forbade entering lunar orbit unless all fuel cells were operational"; third O2 tank added post-accident (prose only, not modeled).
- LM descent 22,783 lb, DPS 10125 lbf, throttle 10–60 %, Isp 311 s, 18000 lb propellant.
- LM ascent 10300 lb gross, 4740 lb dry, APS 3500 lbf, 5187 lb propellant, 16 RCS × 100 lbf.
- AGC 2,048 erasable words, 36,864 rope words, 16-bit, 2.048 MHz, ~2,800 ICs.

## Obstacles (as reported)
- `redefines` must use the emitted SysML camelCase name (e.g. `specificImpulse`), not the Rust field name; the audit error doesn't say so.
- `lint duplicate_part_shape` forced abstract parents.
- A KB article holds F-1 figures for an excluded mission; ignored.
- Apollo 11 mission article not read → no mission-specific Apollo 11 data beyond shared hardware.
- First `rsysdsl note` went to the default trace path (no --trace-log); later ones used it.
