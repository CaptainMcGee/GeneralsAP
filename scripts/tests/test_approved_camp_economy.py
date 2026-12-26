"""Approved values and preservation boundaries; no game or payout acceptance."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from test_foundry_content import c

ROOT=Path(__file__).resolve().parents[2]
DONOR=ROOT.parent.parent/'46e5/GeneralsAP'
economy=importlib.import_module('_foundry_offline.content_framework')


class ApprovedCampEconomyTests(unittest.TestCase):
    @unittest.skipUnless(DONOR.is_dir(), 'Archived 46e5 donor checkout not present')
    def test_new_profile_matches_canonical_settings_and_has_fresh_identity(self):
        document=json.loads((ROOT/'Data/Archipelago/contracts/foundry_combat_profile.json').read_text())
        profile=document['profile']
        canonical=DONOR/'Data/Archipelago/cluster_tier_scaling.json'
        self.assertEqual(profile['scaling'],json.loads(canonical.read_text()))
        self.assertEqual(profile['inputHashes']['Data/Archipelago/cluster_tier_scaling.json'],
                         hashlib.sha256(canonical.read_bytes()).hexdigest())
        self.assertEqual(document['combatProfileHash'],c.digest(profile))
        self.assertNotEqual(document['combatProfileHash'],'b1ec961f9ddf50a25a1bb44952161b4676877cc47c5dd4cfe69c5bdd7aa10e7a')
        self.assertEqual(profile['scaling']['gameDifficulty']['medium'],{
            'easy':{'hpMult':2.0,'dmgMult':0.8,'veterancyRank':1},
            'medium':{'hpMult':3.5,'dmgMult':1.5,'veterancyRank':2},
            'hard':{'hpMult':5.0,'dmgMult':2.0,'veterancyRank':3}})

    @unittest.skipUnless(DONOR.is_dir(), 'Archived 46e5 donor checkout not present')
    def test_source_presets_match_new_stats_not_installed_profiles(self):
        files=[DONOR/'Data/INI/UnlockableChecksDemo.ini',
            *list((DONOR/'Data/Archipelago/runtime_profiles').glob('*/Data/INI/UnlockableChecksDemo.ini'))]
        for file in files:
            values=dict(line.split('=',1) for line in file.read_text().splitlines()
                        if '=' in line and not line.lstrip().startswith(';'))
            values={k.strip():v.split(';')[0].strip() for k,v in values.items()}
            if 'EasyTierHPMult' not in values:continue
            with self.subTest(file=file):
                for key,value in [('EasyTierHPMult',2),('EasyTierDamageOutputScalar',0.8),
                                  ('MediumTierHPMult',3.5),('MediumTierDamageOutputScalar',1.5)]:
                    self.assertEqual(float(values[key]),value)

    def test_cache_amount_is_one_time_not_starting_cash_or_progression(self):
        cache=economy.ECONOMY_ITEM_EFFECTS['Supply Cache']
        self.assertEqual(cache.amount_per_item,1000)
        self.assertEqual(cache.effect_key,'cash_drop_once')
        self.assertEqual(cache.default_classification,'filler')
        self.assertIsNone(cache.runtime_field) # Do not advertise unimplemented native delivery.
        self.assertEqual(economy.ECONOMY_ITEM_EFFECTS['Progressive Starting Money'].amount_per_item,2000)
        self.assertEqual(economy.production_multiplier_for_copies(12,25),4)

    def test_existing_registered_camp_setup_disables_training_and_preserves_start_rank(self):
        source=(ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/APCampSetup.cpp').read_text()
        self.assertIn('xp->setVeterancyLevel((VeterancyLevel)camp.veterancyRank, FALSE); xp->setTrainable(FALSE);',source)
        self.assertIn('if (owns(obj) && obj->getTeam())',source)
        self.assertIn('obj->getExperienceTracker()->setTrainable(obj->getTemplate()->isTrainable())',source)
        xp=(ROOT/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/ExperienceTracker.cpp').read_text()
        body=xp[xp.index('void ExperienceTracker::addExperiencePoints'):]
        self.assertLess(body.index('if( !isTrainable() )'),body.index('m_currentExperience += amountToGain'))
        self.assertIn('xfer->xferBool(&m_isTrainable)',xp)


if __name__=='__main__':unittest.main()
