from dataclasses import replace
from pathlib import Path
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_foundry_content import c
from _foundry_offline import sequential_traps as t
from _foundry_offline.permanent_rewards import RewardPolicy, require_runtime


class SequentialTrapTests(unittest.TestCase):
    def test_disabled_policy_and_bounded_enabled_contract(self):
        self.assertIsNone(t.policy(RewardPolicy()))
        p=t.policy(replace(RewardPolicy(),trap_percent=5))
        self.assertEqual(p['types'],['production_delay','radar_interference'])
        self.assertEqual(p['id'],'sequential-traps-v1:5:15:30:25:production_delay,radar_interference')
        require_runtime(replace(RewardPolicy(),trap_percent=5,unit_unlock_mode='individual_shared'))
        with self.assertRaises(ValueError):t.policy({})

    def test_saved_delay_is_repeatable_bounded_and_bound_to_receipt(self):
        p=t.policy(replace(RewardPolicy(),trap_percent=5))
        values={t.chosen_delay_frames('seed','slot',n,'production_delay',p) for n in range(1000)}
        self.assertGreater(len(values),400)
        self.assertTrue(all(9000<=value<=27000 and value%30==0 for value in values))
        self.assertEqual(t.chosen_delay_frames('seed','slot',9,'radar_interference',p),
                         t.chosen_delay_frames('seed','slot',9,'radar_interference',p))
        fixed=t.policy(replace(RewardPolicy(),trap_percent=5,trap_delay_max_minutes=5))
        self.assertEqual(t.chosen_delay_frames('seed','slot',0,'production_delay',fixed),9000)
        for seed,slot,seq,kind in [('', 'slot',0,'production_delay'),('seed','slot',True,'production_delay'),
                                  ('seed','slot',-1,'production_delay'),('seed','slot',0,'unknown')]:
            with self.assertRaises(ValueError):t.chosen_delay_frames(seed,slot,seq,kind,p)

    def test_effects_do_not_rewrite_native_radar_or_price(self):
        from archipelago_build_foundry import REPO
        from test_native_boss_admission import function
        root=REPO/'GeneralsMD/Code/GameEngine/Source'
        state=(root/'GameLogic/ArchipelagoState.cpp').read_text()
        tick=function(state,'void ArchipelagoState::updateSequentialTraps(')
        self.assertIn('isGamePaused()',tick);self.assertIn('saveToFile()',tick)
        self.assertNotIn('enableRadar',tick);self.assertNotIn('disableRadar',tick)
        radar=function((root/'Common/RTS/Player.cpp').read_text(),'Bool Player::hasRadar(')
        self.assertIn('isRadarInterferenceActive(this)',radar)
        self.assertIn('m_radarDisabled',radar);self.assertIn('m_disableProofRadarCount',radar)
        production=(root/'GameLogic/Object/Update/ProductionUpdate.cpp').read_text()
        self.assertIn('shouldAdvanceProduction(player)',production)
        thing_core = REPO/'Core/GameEngine/Source/Common/Thing/ThingTemplate.cpp'
        thing_path = thing_core if thing_core.is_file() else (root/'Common/Thing/ThingTemplate.cpp')
        self.assertNotIn('trap',function(thing_path.read_text(),'Int ThingTemplate::calcTimeToBuild(').lower())


if __name__=='__main__':unittest.main()
