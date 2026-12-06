
=== MODELING AGENT FINISHED ===
Built the Type VII model in src/lib.rs; cargo test rc=0, audit and lint clean.

Structure (17 part defs): shared hardware parts (PressureHull, DieselEngineSet, ElectricMotorSet, BatteryBank, PropulsionShafts, Snorkel, TorpedoTubeSet, TorpedoStowage with G7aTorpedo and G7eTorpedo, DeckGun); abstract TypeViiBoat composing them with 4 connections; Type VIIB and VIIC specialize it; U47 specializes TypeViiB and U96 specializes TypeViiC; TypeViiUboatSystem is the single context. Interfaces: abstract TypeViiChannel with TorpedoTransferLink, MechanicalPowerLink, ElectricalPowerLink. Requirements: VII-REQ-001 (snorkel six-knot limit, from the general Submarine snorkel article, not verified as Type VII-specific) and VII-REQ-002 (230 m operating depth, from the U-96 and U-47 articles).

Values are sourced from verified passages: U-47 and U-96 dimensions, displacements, speeds, ranges, 14 torpedoes, and 8.8 cm gun; diesel/motor power converted from PS; G7a and G7e data; VIIB saddle-tank fuel and hull extension; VIIC sonar frame.

Gaps left as TBD: battery voltage and capacity, and bus voltage (the KB lost the Wikipedia spec table and no passage gives them). Not modeled: VIIC/41 and VIIC/42 depth and hull variants, the deck gun removal after 1942, and the Type VII-specific snorkel fit (the snorkel limit is from the general article).
