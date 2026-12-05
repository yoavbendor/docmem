Built the Type VII (focus Type VIIC) model in src/lib.rs. cargo test rc=0 (audit 0 errors/0 warnings, lint clean, rsysdsl check PASS).

Structure (12 concrete/abstract parts): PressureHull (satisfies VII-REQ-002), DieselEngine, ElectricMotor, Battery, Snorkel (satisfies VII-REQ-001), TorpedoArmament (bow 4 / stern 1 tubes, 5 internal, 2 external spares, 0.533 m tube caliber, owns G7a and G7e), abstract Torpedo parent with TorpedoG7a and TorpedoG7e (G7e redefines length and max speed), DeckGun (8.8 cm SK C/35), abstract TypeViiBoat (shared usages, 30 s diving time, battery->motor ElectricalLink), TypeViiCBoat specializing it (17 kn = 8.7456 m/s). Context: TypeViiUboatSystem with one boat part.

Verified values (each with a /// Source line): snorkel raised speed limit 6 kn (3.0867 m/s); base hull 18.5 mm; MAN M6V40/46 2800 bhp (2.088 MW); 4 bow + 1 stern 53.3 cm tubes; 5 torpedoes in tubes; 2 external spares; G7a 533.4 mm, 7163 mm, 1538 kg, 40 kn, 7500 m; G7e 533.4 mm, about 7.2 m, 60-72 kW motors, TIIIa 30 kn and 7500 m; deck gun 88 mm, 776 kg, 3.985 m, 700 m/s, 220 rounds.

TBDs (not in the KB, not invented): absolute diving depth (only "+20%" for VIIC/41), VIIC electric motor rating, battery capacity.

Gaps and limits: the KB lacks the Wikipedia spec table, so VIIC displacement, pressure-hull dimensions, and diesel/motor counts are not modeled. Type VIIB is documented only (internal stern tube, hull extended by 2 m) and is not a separate part, because the context has one boat and an extra class would be an orphan. Interfaces: one electrical link only; the diesel/shaft connections are not modeled because the KB does not give them. Excluded variants were not mentioned.
