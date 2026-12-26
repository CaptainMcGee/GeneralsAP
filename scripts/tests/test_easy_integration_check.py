"""The Easy packet is a preserved-data plan, never a seed or launch grant."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
import tempfile
from argparse import Namespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_prepare_easy_check import prepare, ROOT, read_receipt, main
from test_foundry_content import fixtures


class EasyCheckTests(unittest.TestCase):
    def setUp(self):
        source = fixtures()[0]
        source['missions'] = [{'id': 'toxin', 'mapKey': 'toxin'}]
        rule = source['clusterAccessRules'][0]
        rule.update(clusterId='technical_screen_easy', missionId='toxin')
        rule['enemyUnits'][0].update(count=3, role='core', engineTemplateIds=['Chem_GLAVehicleTechnical'])
        source['clusters'][0]['id'] = 'technical_screen_easy'
        unit = source['unitBuildRules'][-1]
        unit.update(gameCodeLabels=['Chem_GLAVehicleTechnical'], faction='GLA', general='Toxin')
        unit['sourceBuildFacts']['engineLabel'] = 'Chem_GLAVehicleTechnical'
        unit['sourceBuildFacts']['paths'][0]['general'] = 'Toxin'
        self.source = {'kind': 'generalsap_camp_proposal', 'proposedSource': source}
        self.profile = json.loads((ROOT / 'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())
        self.candidate = {'sha256': 'a' * 64, 'installed': False, 'launched': False}

    def make(self):
        return prepare(self.source, self.profile, self.candidate, 'a' * 64)

    def test_counts_exact_variant_and_no_extra_child_checks(self):
        packet = self.make()
        self.assertEqual(len(packet['expectedRootChecks']), 3)
        self.assertEqual({r['template'] for r in packet['expectedRootChecks']}, {'Chem_GLAVehicleTechnical'})
        self.assertEqual([r['runtimeKey'] for r in packet['expectedRootChecks']],
                         [f'cluster.toxin.c00.u{n:02d}' for n in range(1, 4)])
        from _foundry_offline.constants import cluster_unit_location_id
        self.assertEqual([r['apLocationId'] for r in packet['expectedRootChecks']],
                         [cluster_unit_location_id('toxin', 0, n) for n in range(1, 4)])

    def test_deterministic_and_source_unchanged(self):
        before = deepcopy((self.source, self.profile, self.candidate))
        self.assertEqual(self.make(), self.make())
        self.assertEqual((self.source, self.profile, self.candidate), before)

    def test_not_a_runtime_package_seed_or_evidence(self):
        packet = self.make()
        self.assertFalse(packet['launchAuthorized'])
        self.assertFalse(packet['balanceEvidence'])
        self.assertIsNone(packet['placement'])
        self.assertNotIn('maps', packet)
        self.assertNotIn('recommendations', packet)
        self.assertTrue(all(s['result'] == 'pending_live' for s in packet['stages']))

    def test_keeps_scaling_gate_and_boundaries_uninvented(self):
        packet = self.make()
        self.assertEqual(packet['expectedTierScaling'], self.profile['profile']['scaling']['gameDifficulty']['medium']['easy'])
        self.assertEqual(packet['expectedTierScaling']['veterancyRank'], 1)
        self.assertEqual(packet['camp']['gate'], 'none')
        self.assertEqual(packet['protections'], self.profile['profile']['protection'])
        self.assertEqual([s['id'] for s in packet['stages']], ['before_contact', 'assistance',
                         'boundary_return', 'easy_crush', 'natural_kill', 'bridge_translation', 'reload_reconnect', 'finish'])

    def test_changed_counts_require_review_not_silent_budget_resize(self):
        for rows in ('clusterAccessRules', 'clusters'):
            camp = next(r for r in self.source['proposedSource'][rows]
                        if r.get('clusterId', r.get('id')) == 'technical_screen_easy')
            camp['enemyUnits'][0]['count'] = 8
        with self.assertRaisesRegex(ValueError, 'authored camp changed'):
            self.make()

    def test_changed_profile_or_candidate_rejected(self):
        self.profile['profile']['scaling']['gameDifficulty']['medium']['easy']['hpMult'] = 2
        with self.assertRaisesRegex(ValueError, 'profile identity'):
            self.make()
        self.setUp()
        with self.assertRaisesRegex(ValueError, 'candidate receipt'):
            prepare(self.source, self.profile, self.candidate, 'b' * 64)

    def test_existing_bom_receipts_and_duplicate_key_refusal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'receipt.json'
            path.write_text(json.dumps(self.candidate), encoding='utf-8-sig')
            self.assertEqual(read_receipt(path), self.candidate)
            path.write_text('{"sha256":"first","sha256":"second"}')
            with self.assertRaisesRegex(ValueError, 'Duplicate receipt key'):
                read_receipt(path)

    def test_existing_packet_refused_before_input_reads_or_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            sentinel = out / 'existing-record'
            sentinel.write_bytes(b'preserved')
            with patch('argparse.ArgumentParser.parse_args', return_value=Namespace(out=out)), \
                    patch('archipelago_prepare_easy_check.read') as read:
                with self.assertRaisesRegex(ValueError, 'new isolated packet'):
                    main()
                read.assert_not_called()
            self.assertEqual(sentinel.read_bytes(), b'preserved')


if __name__ == '__main__':
    unittest.main()
