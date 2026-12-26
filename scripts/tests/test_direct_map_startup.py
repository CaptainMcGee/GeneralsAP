"""Extract real startup decisions for console-only native regression checks."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/'GeneralsMD/Code/GameEngine/Source/Common/GameEngine.cpp'


def direct_map_fragment(text):
    start = text.index('\t\tif (TheGlobalData->m_initialFile.isEmpty() == FALSE)')
    end = text.index('\n\t\t//\n', start)
    return text[start:end]


def startup_fragments(text):
    direct = direct_map_fragment(text)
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
        text = SOURCE.read_text()
        if 'm_afterIntro' not in text:
            self.skipTest('Pre-8ff13aa92 m_afterIntro exit guards superseded by Core Intro state machine')
        _, guards = startup_fragments(text)
        for guard in guards:
            self.assertIn('m_initialFile.isEmpty()', guard)
            self.assertIn('m_simulateReplays.empty()', guard)

    def test_direct_map_clears_movie_flags_and_hides_shell(self):
        text = SOURCE.read_text()
        direct = direct_map_fragment(text)
        fields = ('m_playIntro', 'm_breakTheMovie', 'm_shellMapOn') + (('m_afterIntro',) if 'm_afterIntro' in text else ())
        for field in fields:
            self.assertIn('TheWritableGlobalData->'+field+' = FALSE;', direct)
        self.assertIn('TheShell->hideShell()', direct)
        self.assertIn('setupArchipelagoSmokeChallengeLaunch', direct)
        self.assertIn('GAME_SINGLE_PLAYER', direct)

    def test_fixture_contains_actual_branches(self):
        text = SOURCE.read_text()
        if 'm_afterIntro' not in text:
            self.skipTest('Pre-8ff13aa92 m_afterIntro exit guards superseded by Core Intro state machine')
        direct, guards = startup_fragments(text)
        fixture = native_fixture(text)
        for fragment in (direct, *guards):
            self.assertIn(fragment, fixture)
        self.assertNotIn('/* DIRECT */', fixture)


if __name__ == '__main__':
    unittest.main()
