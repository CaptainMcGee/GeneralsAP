"""Derived rule packages preserve saved authoring and never blanket-admit old rows."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from test_foundry_content import c, fixtures
from test_mission_readiness import fixture, seal
from archipelago_mission_candidate import assemble


class CandidateRulesTests(unittest.TestCase):
    def inputs(self, root):
        bundle,_=c.compile_content(*fixtures())
        pack,_=fixture();pack['sourceHash']=bundle['sourceHash'];seal(pack)
        values={'bundle.json':bundle,'source.json':bundle['authoredSource'],'rules.json':pack,
                'contract.json':dict(profile=bundle['combatProfile'],combatProfileHash=bundle['combatProfileHash'])}
        for name,value in values.items(): (root/name).write_text(json.dumps(value),encoding='utf-8')
        return values

    def test_explicit_new_rules_do_not_rewrite_source_or_require_99_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);values=self.inputs(root)
            original={name:(root/name).read_bytes() for name in values}
            before=deepcopy(values['bundle.json'])
            result=assemble(root/'bundle.json',root/'source.json',root/'contract.json',root/'candidate',
                            mission_rules=root/'rules.json')
            self.assertEqual(result['authoredSource'],before['authoredSource'])
            self.assertEqual(result['sourceHash'],before['sourceHash'])
            self.assertEqual(result['combatProfileHash'],before['combatProfileHash'])
            self.assertNotEqual(result['bundleHash'],before['bundleHash'])
            self.assertEqual({name:(root/name).read_bytes() for name in values},original)
            self.assertTrue((root/'candidate/APWorld/generalszh/mission_readiness.py').is_file())

    def test_no_rules_or_mismatched_rules_refuse_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);values=self.inputs(root)
            with self.assertRaisesRegex(ValueError,'Explicit'):
                assemble(root/'bundle.json',root/'source.json',root/'contract.json',root/'candidate')
            self.assertFalse((root/'candidate').exists())
            values['rules.json']['sourceHash']='wrong';seal(values['rules.json'])
            (root/'rules.json').write_text(json.dumps(values['rules.json']),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'mismatched'):
                assemble(root/'bundle.json',root/'source.json',root/'contract.json',root/'candidate',
                         mission_rules=root/'rules.json')
            self.assertFalse((root/'candidate').exists())


if __name__=='__main__':unittest.main()
