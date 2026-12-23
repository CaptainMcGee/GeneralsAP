"""Exercise the console-only clone composer with archive and locale controls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import unittest


SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from archipelago_build_localized_name_map import load_csf_strings
from wnd_workbench import apply_recipe_to_text, flatten_windows, parse_big_index, parse_wnd_text


ROOT = SCRIPTS.parent
UI = ROOT / 'Data/Archipelago/UI'
MENU = 'Window/Menus/MainMenu.wnd'
ENGLISH = 'Data/English/Generals.csf'
ARGS = None


def archive_file(archive, name):
    _, offset, size = next(row for row in parse_big_index(archive) if row[0].casefold() == name.casefold())
    with archive.open('rb') as stream:
        stream.seek(offset)
        return stream.read(size)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_big(path, members):
    index_size = 16 + sum(9 + len(name) for name in members)
    offset = index_size
    records, chunks = [], []
    for name, data in members.items():
        records.append(struct.pack('>II', offset, len(data)) + name.encode('ascii') + b'\0')
        chunks.append(data)
        offset += len(data)
    path.write_bytes(b'BIGF' + struct.pack('<I', offset) + struct.pack('>II', len(records), index_size)
                     + b''.join(records + chunks))


def csf(version=3, language=1):
    voice = b'FrenchVoiceName!'
    first = bytes(byte ^ 255 for byte in 'Élève déjà'.encode('utf-16-le'))
    second = bytes(byte ^ 255 for byte in 'Deuxième texte'.encode('utf-16-le'))
    name = b'GUI:Standard'
    return (struct.pack('<4s5I', b' FSC', version, 1, 2, 0, language)
            + struct.pack('<4sII', b' LBL', 2, len(name)) + name
            + struct.pack('<4sI', b'WRTS', len(first)//2) + first + struct.pack('<I', len(voice)) + voice
            + struct.pack('<4sI', b' RTS', len(second)//2) + second)


@unittest.skipUnless(sys.platform == 'win32', 'Windows framework-dependent bridge proof')
class PlayerCloneSetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ARGS is None:
            raise unittest.SkipTest('Run this focused file with --bridge, --retail and --out')
        cls.stock_menu = archive_file(ARGS.retail / 'WindowZH.big', MENU)
        cls.stock_csf = archive_file(ARGS.retail / 'EnglishZH.big', ENGLISH)

    def clone(self, name, *, english=None, french=None, archives=False):
        root = ARGS.out / name
        menus, setup = root / 'Window/Menus', root / 'Data/Archipelago/Setup'
        menus.mkdir(parents=True)
        setup.mkdir(parents=True)
        for path in (UI / 'Wnd').glob('*.wnd'):
            shutil.copyfile(path, menus / path.name)
        for name in ('main_menu_patch_recipe.json', 'ap_shell_strings.json'):
            shutil.copyfile(UI / name, setup / name)
        if archives:
            for name in ('WindowZH.big', 'EnglishZH.big', 'W3DEnglishZH.big', 'PatchZH.big'):
                shutil.copyfile(ARGS.retail / name, root / name)
        else:
            write_big(root / 'WindowZH.big', {MENU: self.stock_menu})
            if english is not None:
                write_big(root / 'EnglishZH.big', {ENGLISH: english})
            if french is not None:
                write_big(root / 'FrenchZH.big', {'Data/French/Generals.csf': french})
        return root

    def run_clone(self, root, *extra, expect=0):
        result = subprocess.run([str(ARGS.bridge), '--prepare-player-clone', str(root), *extra],
            capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(result.returncode, expect, result.stdout + result.stderr)
        self.assertEqual(list(root.glob('.generalsap-prepare-*.tmp')), [])
        return result.stdout + result.stderr

    def no_publication(self, root):
        self.assertFalse((root / MENU).exists())
        self.assertFalse((root / ENGLISH).exists())
        self.assertFalse((root / 'Data/French/Generals.csf').exists())

    def test_retail_menu_matches_maintainer_and_exact_rerun(self):
        root = self.clone('retail-prepared', archives=True)
        initial = {path.name: sha(path) for path in root.glob('*.big')}
        original_hashes = {name: sha(ARGS.retail / name) for name in initial}
        self.assertEqual(initial, original_hashes)
        self.assertIn('1 locale string tables', self.run_clone(root))
        recipe = json.loads((UI / 'main_menu_patch_recipe.json').read_bytes())
        expected = apply_recipe_to_text(self.stock_menu.decode('latin1'), recipe)
        observed = (root / MENU).read_text(encoding='latin1')
        self.assertEqual(observed, expected)
        original = {row['name'] for row in flatten_windows(parse_wnd_text(self.stock_menu.decode('latin1'))['windows'])}
        updated = {row['name']: row for row in flatten_windows(parse_wnd_text(observed)['windows'])}
        self.assertEqual(set(updated) - original, {'MainMenu.wnd:ButtonArchipelago'})
        self.assertFalse(original - updated.keys())
        self.assertEqual(updated['MainMenu.wnd:ButtonArchipelago']['screen_rect']['UPPERLEFT'], [540, 182])
        self.assertEqual(updated['MainMenu.wnd:ButtonArchipelago']['screen_rect']['BOTTOMRIGHT'], [748, 214])
        generated_csf = root / ENGLISH
        output = generated_csf.read_bytes()
        self.assertEqual(output[:8], self.stock_csf[:8])
        self.assertEqual(output[16:len(self.stock_csf)], self.stock_csf[16:])
        merged = load_csf_strings(generated_csf)
        additions = json.loads((UI / 'ap_shell_strings.json').read_bytes())
        self.assertEqual({key: merged[key] for key in additions}, additions)
        later = {name: sha(root / name) for name in (MENU, ENGLISH)}
        times = {name: (root / name).stat().st_mtime_ns for name in later}
        self.assertIn('already prepared', self.run_clone(root))
        self.assertEqual({name: sha(root / name) for name in later}, later)
        self.assertEqual({name: (root / name).stat().st_mtime_ns for name in times}, times)
        self.assertEqual({name: sha(ARGS.retail / name) for name in initial}, original_hashes)
        self.assertFalse((root / 'Data/Generals.str').exists())
        self.assertFalse((root / 'Data/Archipelago/APShellReviewFixture.json').exists())
        (ARGS.out / 'retail-sha256.json').write_text(json.dumps({'retailArchives': original_hashes, 'outputs': later}, indent=2))

    def test_distinct_locale_tables_keep_headers_and_stock_speech(self):
        french = csf()
        root = self.clone('two-locales', english=self.stock_csf, french=french)
        self.assertIn('2 locale string tables', self.run_clone(root))
        generated = (root / 'Data/French/Generals.csf').read_bytes()
        self.assertEqual(generated[:8], french[:8])
        self.assertEqual(generated[16:len(french)], french[16:])
        self.assertIn(b'FrenchVoiceName!', generated)
        expected_label = json.loads((UI / 'ap_shell_strings.json').read_bytes())['GUI:Archipelago']
        self.assertEqual(load_csf_strings(root / 'Data/French/Generals.csf')['GUI:Archipelago'], expected_label)
        self.assertEqual((root / ENGLISH).read_bytes()[16:len(self.stock_csf)], self.stock_csf[16:])

    def test_corrupt_locale_writes_neither_menu_nor_valid_locale(self):
        root = self.clone('corrupt-locale', english=self.stock_csf, french=csf()[:-1])
        self.assertIn('Truncated stock CSF', self.run_clone(root, expect=1))
        self.no_publication(root)

    def test_existing_loose_files_take_precedence_and_are_preserved(self):
        table = self.clone('existing-table', english=self.stock_csf)
        (table / ENGLISH).parent.mkdir()
        (table / ENGLISH).write_bytes(b'existing locale table')
        self.assertIn('Existing clone file differs', self.run_clone(table, expect=1))
        self.assertEqual((table / ENGLISH).read_bytes(), b'existing locale table')
        self.assertFalse((table / MENU).exists())
        menu = self.clone('existing-menu', english=self.stock_csf)
        (menu / MENU).write_bytes(b'local menu')
        self.assertIn('Existing clone file differs', self.run_clone(menu, expect=1))
        self.assertEqual((menu / MENU).read_bytes(), b'local menu')
        self.assertFalse((menu / ENGLISH).exists())
        text = self.clone('existing-text', english=self.stock_csf)
        (text / 'Data/Generals.str').write_text('existing local strings')
        self.assertIn('takes priority', self.run_clone(text, expect=1))
        self.assertEqual((text / 'Data/Generals.str').read_text(), 'existing local strings')
        self.no_publication(text)

    def test_partial_staging_failure_rolls_back_created_outputs(self):
        root = self.clone('locale-write-denied', english=self.stock_csf, french=csf())
        denied = root / 'Data/French'
        denied.mkdir()
        existing = denied / 'keep.txt'
        existing.write_text('leave this file alone')
        icacls = Path(os.environ['SystemRoot']) / 'System32/icacls.exe'
        deny = subprocess.run([str(icacls), str(denied), '/deny', '*S-1-1-0:(WD)'],
            capture_output=True, text=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(deny.returncode, 0, deny.stdout + deny.stderr)
        try:
            self.assertIn('denied', self.run_clone(root, expect=1).lower())
            self.no_publication(root)
            self.assertEqual(existing.read_text(), 'leave this file alone')
        finally:
            restore = subprocess.run([str(icacls), str(denied), '/remove:d', '*S-1-1-0'],
                capture_output=True, text=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(restore.returncode, 0, restore.stdout + restore.stderr)

    def test_fixture_missing_page_and_combined_bridge_mode_are_refused(self):
        root = self.clone('review-fixture', english=self.stock_csf)
        (root / 'Data/Archipelago/APShellReviewFixture.json').write_text('{}')
        self.assertIn('review fixture', self.run_clone(root, expect=1))
        self.no_publication(root)
        missing = self.clone('page-missing', english=self.stock_csf)
        (missing / 'Window/Menus/APConnect.wnd').unlink()
        self.assertIn('APConnect.wnd', self.run_clone(missing, expect=1))
        self.no_publication(missing)
        extra = self.clone('unexpected-argument', english=self.stock_csf)
        self.assertIn('Usage', self.run_clone(extra, '--once', expect=1))
        self.no_publication(extra)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bridge', type=Path, required=True)
    parser.add_argument('--retail', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    ARGS = parser.parse_args()
    for attr in ('bridge', 'retail', 'out'):
        setattr(ARGS, attr, getattr(ARGS, attr).resolve())
    if not ARGS.out.is_relative_to(ROOT / 'build/archipelago'):
        parser.error('--out requires a fresh ignored integration directory')
    ARGS.out.mkdir()
    unittest.main(argv=[sys.argv[0], '-v'])
