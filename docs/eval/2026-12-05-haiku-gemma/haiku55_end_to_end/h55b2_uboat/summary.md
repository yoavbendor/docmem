Model `TypeViiUboat` (src/lib.rs) passes cargo test rc=0: 0 compiler errors, 0 OMG audit warnings, 0 lint findings. Structure: Types (ElectricalPower item, ElectricalSource port, ElectricalBusLink interface); Requirements (SnorkelRaisedSpeedRequirement 6 kn = 3.087 m/s, OperatingDepthRequirement 230 m with evidence, DiveTimeRequirement 30 s); Subsystems (abstract TypeViiClass holding PressureHull, DieselEngineSet, ElectricMotorSet, BatteryBank, Snorkel, TorpedoTubeSet, DeckGun, abstract TorpedoBase with TorpedoG7a and TorpedoG7e; TypeViiB and TypeViiC specialize TypeViiClass; U47 specializes TypeViiB and U96 specializes TypeViiC, with boat-specific dimensions, displacement, speeds, ranges, power, depth and 14 torpedoes; U96 redefines maxSurfaceSpeed); Context (TypeViiUboatSystem composing u47 and u96). Every attribute carries a Source line quoting the KB section and line.

Gaps and caveats:
- The Wikipedia Type VII spec table is missing from the KB. Base Type VIIC displacement, dimensions and depth are a TBD on TypeViiC, and the VIIC-specific diving depth is not modeled.
- G7e run range is tbd_value: the KB gives 5000 m (TII/TIII) and 7500 m (TIIIa) with no version given for Type VII.
- Bus power levels on ElectricalPower are tbd_value; the KB gives no electrical figures.
- The snorkel 6 kn limit comes from the generic "Submarine snorkel" article, not a Type VII-specific passage.
- Battery compartment count (2) and the motor-to-battery bus connection come from the generic "U-boat design and layout" article.
- The 30 s dive time is stated in the source as an achieved result, not a "shall". It is modeled as a limit and noted as such.
- Type VIIB appears as a variant (saddle tank fuel, 40 t); U-47 is the VIIB boat, U-96 the VIIC boat.
- Excluded variants are not mentioned anywhere in the model.
- In the first tool call I passed no rust_code, so that run tested nothing and did not change the file.
