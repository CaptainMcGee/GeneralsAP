# Bridge Fixtures Schema Status

- **Legacy v1 local/demo fixtures** (`schemaStatus: "legacy-v1-demo-fixture"`):
  - `minimal_progression.json`
  - `mixed_progression.json`
  - `almost_exhausted_pool.json`
  - `post_exhaustion_pool.json`
  - Paired with legacy Tank-only fallback `Data/Archipelago/mission_check_rewards.json`. Kept for backwards-compatible local/fallback bridge tests.
- **Canonical v2 inbound example** (`schemaStatus: "canonical-v2-example"`):
  - `canonical_v2_inbound_example.json` (matches `Data/Archipelago/Slot-Data-Format.md` `slotDataVersion: 2`).
- **Human demo fixtures**:
  - `human_demo_tank.json`, `human_demo_all_generals.json` (validated by `test_archipelago_data_pipeline.py`).
