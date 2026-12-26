"""Retail menu parsing controls; no archive extraction or game execution."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import unittest

from inspect_unit_support_sources import definition_blocks, field_values


class SourceAuditTests(unittest.TestCase):
    def test_upgrade_menu_does_not_hide_initial_purchase_menu(self):
        body = ('  CommandSet = BarracksMenu\n'
                '  Behavior = CommandSetUpgrade Module\n'
                '    CommandSet = AlternateMenu ; requires an upgrade\n  End\n')
        self.assertEqual(field_values(body, 'CommandSet'),
                         ['BarracksMenu', 'AlternateMenu'])

    def test_uppercase_terminators_do_not_swallow_following_definitions(self):
        text = (
            'CommandSet Previous\r\n  1 = Before\r\nEND\r\n'
            'CommandSet Demo_GLAWorkerCommandSet\r\n  1 = Worker\r\nEnd\r\n'
            'CommandSet Demo_GLABarracksCommandSet\r\n  1 = Rebel\r\nEND\r\n'
        )
        blocks = definition_blocks(text, 'CommandSet')
        self.assertEqual(set(blocks), {'Previous', 'Demo_GLAWorkerCommandSet',
                                       'Demo_GLABarracksCommandSet'})
        self.assertNotIn('Rebel', blocks['Previous'])
        self.assertIn('Rebel', blocks['Demo_GLABarracksCommandSet'])

    def test_comments_indentation_and_partial_file_overrides(self):
        base = 'CommandButton Keep\n Object = UnitA\nEnd\n'
        base += 'CommandButton Replace ; native entry\n Object = Old\nEnd\n'
        patch = '  CommandButton Replace ; override\n Object = New\n  END ; done\n'
        blocks = definition_blocks(base, 'CommandButton')
        blocks.update(definition_blocks(patch, 'CommandButton'))
        self.assertEqual(set(blocks), {'Keep', 'Replace'})
        self.assertIn('UnitA', blocks['Keep'])
        self.assertIn('New', blocks['Replace'])
        self.assertNotIn('Old', blocks['Replace'])


if __name__ == '__main__':
    unittest.main()
