# rsysdsl Type VII model run summary

## Final status
- `cargo test` (in /home/user/work/models/type_vii): 3 passed, 0 failed (model_emits_and_audits_zero_errors_zero_warnings, model_is_lint_clean, snorkel_speed_limit_is_six_knots_in_si).
- `rsysdsl check /home/user/work/models/type_vii --format markdown`:
  `PASS rsysdsl check (/home/user/work/models/type_vii, reached lint)`
  `Emitted: /home/user/work/models/type_vii/target/type_vii_uboat.sysml`
- `rsysdsl audit --files target/type_vii_uboat.sysml --stdlib --strict`: ok=true, validation_errors=0, validation_warnings=0, total_requirements=3, satisfied_requirements=3, orphan_requirements=[], findings=[], tbd_count=5.
- `rsysdsl lint --strict`: CLEAN (0 warnings, 0 info findings, 16 parts: 4 abstract bases, 11 specializations, 5 redefinitions).

## Verify iterations: 5
1. cargo test: compile errors. Specialized parts did not expose inherited ports as Rust fields.
2. Added `#[sysml::port(redefines)]` re-declarations. Compiles; audit and lint tests failed.
3. `rsysdsl check` audit error: `redefines = "hull_thickness"` unresolved. The emitted SysML name is camelCase, so the value must be `hullThickness`.
4. `rsysdsl check` lint warning `duplicate_part_shape` on TypeViiCHull and TypeViiBHull. Fixed with an abstract `PressureHull` parent that holds the shared features.
5. All green.

## Model contents
Parts (16): PressureHull (abstract), TypeViiCHull, TypeViiC41Hull, TypeViiBHull, DieselEngine (abstract), MannDieselEngine, GermaniawerftDieselEngine, ElectricMotor, Battery, Snorkel, TorpedoTubeBank, Torpedo (abstract), G7aTorpedo, G7eTorpedo, DeckGun, TypeViiSubmarine (context).
Interfaces: abstract TypeViiLink with TorpedoLoadLink, AirIntakeLink, ElectricPowerLink, MechanicalPowerLink.
Requirements (3): TVII-REQ-001 snorkel speed limit; TVII-REQ-002 diving time 30 s; TVII-REQ-003 Type VIIC/41 diving-depth increase of 20 %.
Context connections: snorkel -> diesel air intake; diesel -> motor (mechanical); battery -> motor (electric); tube bank -> G7a and G7e.

## Facts modeled, with source section and verified quote
(All quotes come from `docmem read` output with [status: ok].)
- Hull is single-hull, outer hull is pressure hull. Type VII submarine › Design: "The Type VII was designed as a single-hull submarine, meaning that the outer hull was also the pressure hull."
- Diving time 30 s. Type VII submarine › Design: "...which resulted in a very short diving time of 30 seconds."
- Hull 18.5 mm to 21 mm, +20 % diving depth (VIIC/41). Type VII submarine › Subclasses › Type VIIC › Type VIIC/41: "By increasing the thickness of the hull from 18.5 mm to 21 mm mm, diving depth increased by 20%." (source typo "mm mm" kept in the quote).
- Operating depth up to 230 m, reference boat U-96. German submarine U-96 (1940) › Design: "The boat was capable of operating at depths of up to 230 m."
- U-96 speeds: "maximum surface speed of 17.7 kn and a maximum submerged speed of 7.6 kn" (same section).
- U-96 ranges: "when surfaced, she could travel 8500 nmi at 10 kn" and "when submerged, the boat could operate for 80 nmi at 4 kn" (same section).
- U-96 displacement 769 t surface, 871 t submerged (same section).
- U-96 electric motors: "two AEG GU 460/8–27 double-acting electric motors producing a total of 750 PS" (same section). Converted: 551625 W.
- U-96 diesels: "two Germaniawerft F46 ... diesel engines producing a total of 2800 to 3200 PS" (same section). The model uses 3200 bhp (see next item).
- Diesel engine variants. Type VII submarine › Subclasses › Type VIIC: "A few of the early Type VIIC U-boats were equipped with the 2800 bhp MAN M6V40/46, which gave a top speed of 17 kn, others had the 3200 bhp Germaniawerft F46 which gave a top speed of 17.7 kn." Converted with 1 bhp = 745.7 W: 2.088e6 W and 2.386e6 W.
- Diesel air from the bridge, no exhaust pipe, and motors as generators. U-boat › Interwar years (1919–1939) › U-Boat design and layout: "The diesel engines needed air, which was supplied through a pipe outside the pressure hull from the bridge..." and "The electric motors were driven by the batteries. Alternatively, when driven by the diesel engines, the motors acted as generators for recharging the batteries."
- Type VIIB: standard displacement 517 t; saddle tanks added 2500 nmi at 10 kn. Type VII submarine › Subclasses › Type VIIB: "...standard displacement rose only from 500 t to 517 t." and "saddle tanks with 40 t of fuel added 2500 nmi of range at 10 kn."
- Type VIIB reference boat U-47: "maximum surface speed of 17.9 kn", "when surfaced, she could travel 8700 nmi at 10 kn" (German submarine U-47 (1938) › Design).
- Torpedo tubes: four bow, one stern, 53.3 cm. Type VII submarine › Armament: "All Type VII U-boats were armed with four bow and one stern 53.3 cm torpedo tubes."
- Snorkel: limited to six knots with snorkel raised. Submarine snorkel › Operational limitations: "U-boats with their snorkels raised were limited to six knots to avoid damaging or breaking the tube." Converted: 3.087 m/s.
- Snorkel stowage on Type VII. Submarine snorkel › History: "On Type VII U-boats the snorkel folded forward and was stored in a recess on the port side of the hull". Used as a doc comment only.
- G7a(TI) data. G7a torpedo › Technical data for G7a(TI) torpedo: "Length, prepared for launch with Ka/Kb warhead and Pi1 pistol): 7163 mm"; "Weight (prepared for launch with warhead): 1538 kg"; "Diameter: 533.4 mm (21")"; "Speed: 30 kn ("Weitschuß", WS) / 40 kn ... / 44 kn"; "Max running distance: 12000 m (30 kn) / 7500 m (40 kn) / 5000 m (44 kn)".
- G7e basics. G7e torpedo (line 3): "G7e torpedoes measured 533.4 mm in diameter and about 7.2 m in length."; "...the warhead contained a main charge of 250-280 kg of Schießwolle 36..."
- G7e(TIII) range and speed. G7e torpedo › G7e(TIII): "Range for the TIII was the same as the TII, at 5000 m." and "The TIIIa had a range of 7500 m and could achieve 30 kn." The model uses 5000 m and 30 kn.
- 8.8 cm SK C/35 gun. 8.8 cm SK C/35 naval gun › Description: "The 8.8 cm SK C/35 gun weighed 776 kg and had an overall length of 3.985 m..."; "The gun fired a 9.5 kg projectile 88 mm in diameter, and the barrel is sometimes described as 45 caliber."; "The High Explosive (HE) round has a muzzle velocity of 700 m/s."
- Deck gun fitted on Type VII. Type VII submarine › Armament: "The Type VII mounted an 8.8 cm quick-firing deck gun."
- Not modeled, but in the sources: torpedo transfer at sea needs the hatch open and "the U-boat was unable to dive in that state. Hence this could only be done in low-risk areas." (Type VII submarine › Armament). I left it out to keep the model compact.

## TBDs (5, all resolve_by = detailed)
| Element | Reason |
| --- | --- |
| AirFlow::flowRate | air flow rate is not stated in the retrieved passages |
| Battery::energyCapacity | battery energy capacity is not stated in the Type VII passages |
| G7aTorpedo::warheadMass | source gives a 250-300 kg range depending on warhead type |
| G7eTorpedo::mass | torpedo mass is not stated in the retrieved G7e passages |
| G7eTorpedo::warheadMass | source gives a 250-280 kg range of Schiesswolle 36 |
Not TBD but missing: diving depth (maximum test or operating depth for the Type VII class) is not given in any retrieved passage. The only figure is 230 m for the reference boats U-96 and U-47, which the model records as operating_depth_max on PressureHull.

## Modelling caveats
- Class-level attributes on TypeViiCHull and TypeViiBHull (surface speed, submerged speed, surfaced range, displacement) are the figures of the single reference boats U-96 and U-47. They are documented as such, not as class averages.
- Unit conversions: 1 kn = 0.514444 m/s; 1 nmi = 1852 m; 1 bhp = 745.7 W; 1 PS = 735.499 W.
- The VIIC/41 requirement (TVII-REQ-003) is satisfied by TypeViiC41Hull, which is a specialization and not part of the context. The context uses the VIIC hull and the F46 diesel, matching U-96.
- Excluded types: the retrieved KB passages list other submarine types in "Linked passages" and in text. None of that was used or named in the model. A grep of lib.rs and the emitted .sysml for the excluded type names found nothing.

## Obstacles
- docmem `read` output truncated long passages in the bash display ("[… omitted …]"). I read the full output from the saved tool-results file instead.
- Inherited ports are not visible as Rust fields on specialized parts, so each specialization re-declares them with `#[sysml::port(redefines)]`.
- `redefines = "..."` must use the emitted camelCase name (`hullThickness`), not the Rust field name.
- lint `duplicate_part_shape` on sibling hulls. Fixed by an abstract PressureHull parent.
- The scaffold placeholder tests were replaced. The two audit and lint tests were kept.
