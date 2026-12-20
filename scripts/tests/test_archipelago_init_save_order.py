"""Source-wiring checks only. No engine, native build, profiles or saves run."""
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'


def init_body(text):
    start = text.index('void ArchipelagoState::init( void )')
    return text[start:text.index('\nvoid ArchipelagoState::reset(', start)]


def directory_ready_before_import(text):
    body = init_body(text)
    return body.index('TheFileSystem->createDirectory(saveDir);') < body.index('importBridgeState(FALSE);')


class InitialSaveOrderTests(unittest.TestCase):
    def test_first_receipt_cannot_precede_save_directory_preparation(self):
        text = SOURCE.read_text()
        body = init_body(text)
        self.assertTrue(directory_ready_before_import(text))
        create = body.index('TheFileSystem->createDirectory(saveDir);')
        self.assertLess(create, body.index('loadFromFile();'))
        self.assertLess(create, body.index('initializeBridgePaths();'))
        self.assertEqual(body.count('TheFileSystem->createDirectory(saveDir);'), 1)
        self.assertIn('if (TheFileSystem && !saveDir.isEmpty())', body[:create])
        self.assertLess(body.index('if (m_initialized)'), create)

    def test_late_directory_negative_control(self):
        text = SOURCE.read_text()
        old_path = os.environ.get('GENERALSAP_INIT_ORDER_BEFORE')
        if old_path:
            previous = Path(old_path).read_text()
        else:
            block = '\tif (TheFileSystem && !saveDir.isEmpty())\n\t\tTheFileSystem->createDirectory(saveDir);\n'
            previous = text.replace(block, '', 1)
            point = previous.index('\tif (TheFileSystem && !TheFileSystem->doesFileExist(m_saveFilePath.str()))')
            previous = previous[:point] + block + previous[point:]
        self.assertFalse(directory_ready_before_import(previous), 'Late-directory control no longer reproduces the old ordering')

    def test_receipt_order_and_existing_progress_protections_are_unchanged(self):
        text = SOURCE.read_text()
        body = init_body(text)
        self.assertLess(body.index('loadFromFile();'), body.index('importBridgeState(FALSE);'))
        self.assertNotIn('wipeProgress', body)
        self.assertNotIn('explicitReset', body)
        self.assertIn('if (TheFileSystem && !TheFileSystem->doesFileExist(m_saveFilePath.str()))', body)
        self.assertIn('saveToFile();', body)
        old_path = os.environ.get('GENERALSAP_INIT_ORDER_BEFORE')
        if old_path:
            previous = Path(old_path).read_text()
            self.assertEqual(text.replace(body, ''), previous.replace(init_body(previous), ''),
                             'Save writer, identity checks, receipt handling or another method changed')


if __name__ == '__main__':
    unittest.main()
