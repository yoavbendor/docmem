Built the Type VII U-boat rsysdsl model in /home/user/work/models/gemma_uboat/src/lib.rs. cargo test returns rc=0: 0 compiler errors, 0 audit warnings, 0 lint findings.

Scope: Type VIIC as the base, with Type VIIB details (saddle-tank fuel, hull extension, displacement, diesels) where the KB distinguishes them.

Parts (9 children of TypeViiUboatSystem): PressureHull, DieselEngine, ElectricMotor, Snorkel, TorpedoTubeSet, G7eTorpedo, G7aTorpedo, DeckGun, SaddleTankFuel. One interface, SnorkelGasLink (snorkel to diesel intake). Requirements: UBOAT-SNORKEL-001 (snorkel raised limited to six knots = 3.0867 m/s) and UBOAT-DEPTH-001 (diving depth, TBD).

Verified facts, all read with [status: ok]: snorkel six-knot limit and head-valve/ballcock behaviour; 8.8 cm SK C/35 specs (776 kg, 3.985 m, 9.5 kg, 700 m/s, 12000 EFC); 53.3 cm tubes (four bow, one stern) and spares; G7e 533.4 mm / ~7.2 m, TII range 5000 m and 30 kn; VIIB 2 m hull extension, 40 t saddle-tank fuel for 2500 nmi at 10 kn, 500→517 t displacement, MAN 2800 bhp and Germaniawerft 3200 bhp; VIIC 0.6 m sonar frame, 18.5→21 mm plate for VIIC/41 (+20% depth), ~30 s dive time.

TBD / gaps (not invented):
- Absolute diving depth: the KB gives only the relative +20% for VIIC/41.
- Submarine electric motor power and battery data: no verified passage. The 60–72 kW figures belong to the G7e torpedo.
- G7a range and speed: the KB only describes it as wet-heater steam-driven.
- Seed facts not carried over: several seed items (e.g. 'full frame 0.6 m' and the compressor replacement) were confirmed, but I did not use seed entries I could not match to a read passage.

Excluded variants were not modeled or mentioned. Mines, the 2 cm AA guns and the VIIE/VIIA subclasses are outside the modeled scope.
