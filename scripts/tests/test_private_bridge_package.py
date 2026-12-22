from pathlib import Path
import json
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_prepare_private_bridge import FILES, MARKER, inspect, prepare


class PrivatePackageTests(unittest.TestCase):
    def test_new_only_exact_artifacts_no_progress_or_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'source'; source.mkdir()
            for name in FILES:
                (source / name).write_bytes(('SYNTHETIC ' + name).encode())
            (source / 'BridgeSession.json').write_text('must not copy')
            before = {p.name: p.read_bytes() for p in source.iterdir()}
            pins = inspect(source)
            self.assertEqual(before, {p.name: p.read_bytes() for p in source.iterdir()})
            self.assertFalse((root / 'inspect-created-output').exists())
            out = root / 'new'
            contract = prepare(source, out)
            self.assertEqual(contract['files'], pins)
            self.assertEqual(inspect(out / 'Bridge'), pins)
            profile = out / 'UserData/Archipelago'
            self.assertEqual((profile / 'PrivateBridgeProfile.v1').read_bytes(), MARKER)
            self.assertEqual((profile / 'Bridge-Launch.json').read_bytes(), (out / 'Bridge/Bridge-Package.json').read_bytes())
            self.assertEqual(set(p.name for p in profile.iterdir()), {'PrivateBridgeProfile.v1', 'Bridge-Launch.json'})
            self.assertEqual(before, {p.name: p.read_bytes() for p in source.iterdir()})
            snapshot = (profile / 'Bridge-Launch.json').read_bytes()
            with self.assertRaises(ValueError): prepare(source, out)
            self.assertEqual((profile / 'Bridge-Launch.json').read_bytes(), snapshot)
            with self.assertRaises(ValueError): prepare(source, source / 'nested')
            (source / FILES[0]).unlink()
            with self.assertRaises(ValueError): prepare(source, root / 'incomplete')
            self.assertFalse((root / 'incomplete').exists())


if __name__ == '__main__': unittest.main()
