# P1 checkpoint recovery

The trusted controller rechecks scope and obtains a checkpoint digest from an independent record before calling recover_mission_projection. Use payload_digest({"state": state, "evidence": evidence_items}) at checkpoint creation. Preserve array order. Never accept a digest supplied alongside an untrusted request as authority.

This additive Python interface consumes existing v0.1 state plus authorized evidence. A valid ACTIVE checkpoint must satisfy CR-01 through CR-06. PermissionError or invalid input stops recovery. A blocker suppresses the suggested action. No mutation rights transfer. State.open maps to commitments, absent unknowns remain null. The projection is detached and disposable.

Run python3 -m unittest discover -s tests -p test_mission_projection.py. Synthetic replay only. Live controller integration, durable pin storage and provider handoff remain open. Rollback by reverting the additive interface.
