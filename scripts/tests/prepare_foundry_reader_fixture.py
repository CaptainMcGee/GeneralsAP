"""Generate labelled synthetic content for offline reader tests, never a game run."""
import json
from pathlib import Path
from test_foundry_content import fixtures, c

ROOT = Path(__file__).resolve().parents[2]
args = list(fixtures())
args[3] = json.loads((ROOT / 'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())['profile']
bundle, report = c.compile_content(*args)
assert not report['errors']
slot = c.build_seed_data(bundle, 'synthetic-reader-test', 'Tester', 'offline-test', starter_generals=(0, 3, 6))
slot['fixtureOnly'] = True
output = ROOT / 'build/archipelago/foundry-integration-20261023-b/reader-fixture.json'
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(slot, indent=2), encoding='utf-8')
print(output)
