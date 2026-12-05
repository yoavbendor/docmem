Model `TypeViiUboat` (src/lib.rs) builds, passes cargo test rc=0 (audit 0 errors/0 warnings, lint clean). Built from verified type_vii KB facts only.

Structure: Types (ElectricPowerFlow item, ElectricPowerPort); Requirements (TYPE-VII-REQ-001 snorkel raised speed limit 6 kn = 3.0867 m/s; -002 operating depth 230 m; -003 five torpedo tubes); Subsystems (PressureHull 21 mm VIIC/41, DieselEngine x2, ElectricMotor x2 with power_in port, Battery with TBD capacity, Snorkel satisfying REQ-001, TorpedoTube 0.533 m, DeckGun 8.8 cm SK C/35 (776 kg, 3.985 m, 9.5 kg projectile, 700 m/s, 45 cal), TorpedoG7a (7.163 m, 1538 kg, 250 kg warhead lower bound, WS/NS/SS speeds), TorpedoG7e (G7es TIV Falke, 20 kn, 7500 m)); abstract TypeViiSubmarine shared hardware and power/shaft/tube attributes; abstract TypeViiBSubmarine and TypeViiCSubmarine specializing it; U47Boat (Type VIIB, specializes TypeViiB, 753/857 t, 66.50 m, 17.9 kn surface, 8 kn submerged, 14 torpedoes, 230 m) and U96Boat (Type VIIC, specializes TypeViiC, 769/871 t, 67.10 m, 17.7 kn, 230 m, satisfies REQ-002); context composes both boats.

Units: knots to m/s, t to kg, PS to W (1 PS = 735.5 W), with original values in each /// Source note. Power uses lower bounds of the 2800–3200 PS range.

Gaps left as TBD (not in verified KB text): Type VII battery capacity; generic Type VII/VIIC max operating depth (the Wikipedia spec table is missing from the KB); electrical power flow value. Not modeled for lack of verified facts: explicit diesel-to-motor or battery-to-motor connections, VIIC general dimensions, G7e facts beyond the TIV variant, and the Type VIIB 'four requirements' (non-numeric).

Excluded variants were not modeled.
