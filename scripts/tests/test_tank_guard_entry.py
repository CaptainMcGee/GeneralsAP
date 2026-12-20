"""Headless guard-method checks; no game, rendering, audio or authored-data writes."""
import os
from pathlib import Path
import struct
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
GUARD = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/AI/AIGuard.cpp'
BEHAVIOR = ROOT / 'GeneralsMD/Code/GameEngine/Source/GameLogic/APCombatBehavior.cpp'


def method(source, signature):
    start = source.index(signature)
    # These class methods use a column-zero closing brace only at function end.
    return source[start:source.index('\n}', start) + 2]


class TankGuardEntryTests(unittest.TestCase):
    def test_compiled_production_methods_and_old_source_negative_controls(self):
        output, compiler, original = (os.environ.get(name) for name in
            ('GENERALSAP_GUARD_TEST_OUT', 'GENERALSAP_GUARD_TEST_CL', 'GENERALSAP_GUARD_BEFORE'))
        if not output or not compiler or not original:
            self.skipTest('Explicit isolated output/compiler/source backup required; no implicit builds')
        folder = Path(output).resolve()
        self.assertTrue(folder.is_relative_to(ROOT / 'build/archipelago'))
        folder.mkdir(exist_ok=False)
        guard, behavior = GUARD.read_text(), BEHAVIOR.read_text()
        old = Path(original).read_text()
        fixture = Path(__file__).with_name('tank_guard_entry.cpp.in').read_text()
        replacements = {
            '/* CAMP_SCOPE */': method(behavior, 'Bool APCombatBehavior::isCampUnit('),
            '/* DEFEND_AREA */': method(behavior, 'Bool APCombatBehavior::isWithinCampDefendRadius('),
            '/* INNER_ENTER */': method(guard, 'StateReturnType AIGuardInnerState::onEnter('),
            '/* OUTER_ENTER */': method(guard, 'StateReturnType AIGuardOuterState::onEnter('),
            '/* RETURN_ENTER */': method(guard, 'StateReturnType AIGuardReturnState::onEnter('),
            '/* RETURN_EXIT */': method(guard, 'void AIGuardReturnState::onExit('),
            '/* RETURN_XFER */': method(guard, 'void AIGuardReturnState::xfer('),
        }
        for name, override, error in (
            ('current', {}, None),
            ('old-inner', {'/* INNER_ENTER */': method(old, 'StateReturnType AIGuardInnerState::onEnter(')},
             'untargeted initial guard reported a false warning'),
            ('old-return', {'/* RETURN_ENTER */': method(old, 'StateReturnType AIGuardReturnState::onEnter(')},
             'camp already in defend area still attempted a center path'),
            ('old-outer', {'/* OUTER_ENTER */': method(old, 'StateReturnType AIGuardOuterState::onEnter(')},
             'outer guard has false startup warning'),
        ):
            text = fixture
            for key, value in {**replacements, **override}.items():
                self.assertEqual(text.count(key), 1)
                text = text.replace(key, value)
            cpp, exe = folder / (name + '.cpp'), folder / (name + '.exe')
            cpp.write_text(text, encoding='ascii')
            command = [compiler, '/nologo', '/EHsc', '/std:c++17', '/W3', '/Z7',
                '/I' + str(ROOT / 'GeneralsMD/Code/GameEngine/Include'), str(cpp),
                '/Fo' + str(folder / (name + '.obj')), '/Fe' + str(exe),
                '/link', '/SUBSYSTEM:CONSOLE', '/PDB:' + str(folder / (name + '.pdb'))]
            built = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=30,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            (folder / (name + '.compile.txt')).write_text(built.stdout + built.stderr)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            with exe.open('rb') as stream:
                stream.seek(0x3c)
                offset = struct.unpack('<I', stream.read(4))[0]
                stream.seek(offset + 24 + 68)
                self.assertEqual(struct.unpack('<H', stream.read(2))[0], 3, 'Only console fixtures may run')
            checked = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=5,
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            (folder / (name + '.result.txt')).write_text(checked.stdout + checked.stderr)
            if error:
                self.assertNotEqual(checked.returncode, 0)
                self.assertIn(error, checked.stderr)
            else:
                self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
                self.assertEqual(checked.stdout.strip(), 'PASS 26 production guard entry/return cases')

    def test_invalid_initial_target_is_separate_from_a_missing_assigned_enemy(self):
        body = method(GUARD.read_text(), 'StateReturnType AIGuardInnerState::onEnter(')
        initial = body.index('getNemesisID() == INVALID_ID')
        self.assertLess(initial, body.index('findObjectByID'))
        self.assertEqual(body.count('Unexpected null nemesis in AIGuardInnerState.'), 2)
        self.assertNotIn('setNemesisID', body)

    def test_return_uses_existing_area_without_moving_its_center_or_expanding_radius(self):
        body = method(BEHAVIOR.read_text(), 'Bool APCombatBehavior::isWithinCampDefendRadius(')
        self.assertIn('isCampUnit(obj)', body)
        self.assertIn('camp->center.x', body)
        self.assertIn('camp->center.y', body)
        self.assertIn('camp->defendRadius * camp->defendRadius', body)
        self.assertNotIn('maxChaseRadius', body)
        self.assertNotIn('aiMove', body)
        self.assertNotIn('setPosition', body)
        body = method(GUARD.read_text(), 'StateReturnType AIGuardReturnState::onEnter(')
        self.assertLess(body.index('isWithinCampDefendRadius'), body.index('adjustDestination'))
        self.assertIn('return AIInternalMoveToState::onEnter();', body)


if __name__ == '__main__':
    unittest.main()
