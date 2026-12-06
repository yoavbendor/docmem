Built the Type VII (VIIC focus, VIIB noted) model in /home/user/work/models/api_uboat/src/lib.rs. cargo test rc=0: 4/4 tests pass, zero OMG audit warnings, zero lint findings. Contents, all grounded in KB passages read with status ok:
- Types: ElectricalPower and SnorkelAir items; ElectricPowerPort and SnorkelAirPort; ElectricPowerLink and SnorkelAirLink interfaces.
- Requirements: TYPE-VII-REQ-001 snorkel raised speed limit of 6 kn (3.087 m/s); TYPE-VII-REQ-002 30 s design diving time; TYPE-VII-REQ-003 diving depth, with the minimum left as TBD because the KB gives only the VIIC/41 +20% relative gain.
- Subsystems (9 parts): PressureHull (18.5 mm VIIC plate, single-hull), DieselEngine (MAN 2800 bhp converted to 2.088 MW, 17 kn converted to 8.7455 m/s), ElectricMotor, Battery, Snorkel (about 4.5 km exhaust visibility), TorpedoArmament (4 bow + 1 stern 53.3 cm tubes, 2 external spares), G7aTorpedo (533.4 mm, 7163 mm, 1538 kg, 7500 m at 40 kn), G7eTorpedo, DeckGun (8.8 cm SK C/35, 776 kg, 3.985 m, 9.5 kg projectile, 700 m/s, 220 rounds).
- Context: TypeViiCSubmarine with 9 children and two connections (battery to motor, snorkel to diesel).

Open items (TBD, not invented):
- Absolute diving depth.
- VIIC electric motor rating.
- Battery capacity.
- G7e motor power (KB gives only 60–72 kW across versions).
The KB lost the Wikipedia Type VII specification table, so VIIC displacement, speed-by-motor and range are not modeled. Gaps: the KB has no verified battery chemistry or capacity for the Type VII. Excluded variants were not referenced.
