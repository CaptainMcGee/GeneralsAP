import importlib.util
from pathlib import Path
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'archipelago_prepare_connection_acceptance.py'
spec = importlib.util.spec_from_file_location('connection_acceptance', SOURCE)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class AcceptancePreparationTests(unittest.TestCase):
    def test_plan_only_preserves_sources_and_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in module.INPUTS:
                file = root / name; file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text('const bool ACTIONS_VERIFIED = false;' if name == module.INPUTS[2] else 'SYNTHETIC')
            plan = module.inspect(root)
            self.assertFalse((root / 'build').exists())
            self.assertFalse(plan['launchAuthorized'])
            output = root / 'build/new-plan'
            saved = module.prepare(output, root)
            self.assertFalse(saved['packagePrepared'])
            self.assertFalse(saved['reservationCreated'])
            self.assertEqual(saved['sourceHashes'], plan['sourceHashes'])
            self.assertEqual(module.inspect(root)['sourceHashes'], plan['sourceHashes'])
            before = (output / 'acceptance-plan.json').read_bytes()
            with self.assertRaises(ValueError): module.prepare(output, root)
            self.assertEqual((output / 'acceptance-plan.json').read_bytes(), before)
            with self.assertRaises(ValueError): module.prepare(root / 'outside-build', root)
            (root / module.INPUTS[2]).write_text('const bool ACTIONS_VERIFIED = true;')
            with self.assertRaises(ValueError): module.inspect(root)


if __name__ == '__main__': unittest.main()
