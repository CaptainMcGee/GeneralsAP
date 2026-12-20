"""Extract real startup decisions for console-only native regression checks."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/'GeneralsMD/Code/GameEngine/Source/Common/GameEngine.cpp'


def startup_fragments(text):
    start = text.index('\t\tif (TheGlobalData->m_initialFile.isEmpty() == FALSE)')
    end = text.index('\n\t\t//\n', start)
    direct = text[start:end]
    guards = re.findall(r'if\s*\([^;{}]*!TheGlobalData->m_playIntro[^;{}]*\)\s*'
                        r'TheWritableGlobalData->m_afterIntro = TRUE;', text)
    if len(guards) != 2:
        raise ValueError('Expected both initialization exit guards')
    return direct, guards


def native_fixture(text):
    direct, guards = startup_fragments(text)
    template = (Path(__file__).with_name('native_direct_map_startup.cpp.in')).read_text()
    return template.replace('/* DIRECT */', direct).replace('/* GUARD0 */', guards[0]).replace('/* GUARD1 */', guards[1])


class DirectMapStartupTests(unittest.TestCase):
    def test_both_exit_guards_exclude_direct_maps_and_replays(self):
        _, guards = startup_fragments(SOURCE.read_text())
        for guard in guards:
            self.assertIn('m_initialFile.isEmpty()', guard)
            self.assertIn('m_simulateReplays.empty()', guard)

    def test_direct_map_clears_movie_flags_and_hides_shell(self):
        direct, _ = startup_fragments(SOURCE.read_text())
        for field in ('m_playIntro', 'm_afterIntro', 'm_breakTheMovie', 'm_shellMapOn'):
            self.assertIn('TheWritableGlobalData->'+field+' = FALSE;', direct)
        self.assertIn('TheShell->hideShell()', direct)
        self.assertIn('setupArchipelagoSmokeChallengeLaunch', direct)
        self.assertIn('GAME_SINGLE_PLAYER', direct)

    def test_fixture_contains_actual_branches(self):
        text = SOURCE.read_text()
        direct, guards = startup_fragments(text)
        fixture = native_fixture(text)
        for fragment in (direct, *guards):
            self.assertIn(fragment, fixture)
        self.assertNotIn('/* DIRECT */', fixture)


if __name__ == '__main__':
    unittest.main()
