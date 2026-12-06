
=== MODELING AGENT FINISHED ===
Model `TypeViiUboat` passes `cargo test` (rc=0): rustc, OMG stdlib audit (0 errors, 0 warnings), and strict lint are clean. The structural review's orphan findings are addressed for the torpedo variants; see the note on the top-level context below.

Structure (4 packages, names unchanged):
- TypeViiUboatTypes: ElectricPowerItem/AirIntakeItem, ports, interfaces ElectricPowerLink and SnorkelAirLink.
- TypeViiUboatRequirements: SNK-REQ-001 (snorkel-raised speed <= 6 kn = 3.0867 m/s, from "Submarine snorkel › Operational limitations (line 25)") and DEP-REQ-001 (operating depth up to 230 m, from "German submarine U-47 (1938) › Design (line 11)").
- TypeViiUboatSubsystems: shared hardware (PressureHull satisfies DEP-REQ-001; DieselEngineSet 2800-3200 PS; ElectricMotorSet 750 PS; BatteryBank; Snorkel satisfies SNK-REQ-001; TorpedoTubeSet 4 bow + 1 stern 53.3 cm; DeckGun 8.8 cm SK C/35). Abstract Torpedo with G7aTorpedo and G7eTorpedo specializations, both now used as part usages on the abstract TypeViiSubmarine. TypeViiSubmarine composes all hardware with connections. Class defs TypeViiBSubmarine and TypeViiCSubmarine specialize it. Boat instances U47 (Type VIIB) and U96 (Type VIIC) specialize their class and redefine boat-specific values from their articles.
- TypeViiUboatContext: single top-level TypeViiUboatSystem composing U47 and U96.

Gaps (TBD, not invented):
- The KB lost the Type VII spec table: class-level displacement is TBD, and per-boat attributes are "varies by boat" TBDs on the base that boats redefine.
- Battery capacity, snorkel air-intake pressure, and electric power flow are TBD. The battery-to-motor and charging link is an open connect (tbd).
- Type VIIC class-level diving depth is not stated separately. 230 m comes from the U-47 and U-96 articles. VIIC/41 gives only a relative +20%.
- The torpedo load is 14 torpedoes; the source does not split G7a vs G7e per boat, so both torpedo variants are shown as types carried by the class.

Caveats:
- Source PS and knots are converted to W and m/s; nmi to m. Originals are in doc comments.
- TypeViiUboatSystem is the single top-level context the scaffold requires, so nothing uses it. The structural review did not flag it after the torpedo fix.
- Excluded variants (Type II, IX, XXI, Elektroboot, Walter) are not referenced.
