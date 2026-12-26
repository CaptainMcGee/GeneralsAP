"""Shared permissions and custom cash do not invent combat or opening evidence."""
import copy
from dataclasses import replace
import itertools
import json
from pathlib import Path
import re
import sys
import unittest

_THIS_DIR = str(Path(__file__).resolve().parent)
_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1])
for _p in (_SCRIPTS_DIR, _THIS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from test_foundry_content import c, fixtures, Route
from _foundry_offline import individual_units as units, permanent_rewards as rewards
from _foundry_offline.individual_unit_catalog import UNITS
from _foundry_offline.shared_unit_catalog import UNITS as SHARED, CATALOG_HASH
from archipelago_generate_shared_units import catalog, outputs, inspect, signature
from archipelago_build_foundry import REPO, read


class SharedCashTests(unittest.TestCase):
    def test_total_partition_selected_routes_and_no_id_reuse(self):
        members=[k for row in SHARED for k in row[3]]
        self.assertEqual(len(members),len(set(members)))
        self.assertEqual(set(members),{r[0] for r in UNITS})
        self.assertTrue(all(270120000<=r[1]<270130000 for r in SHARED))
        self.assertEqual(len({r[1] for r in SHARED}),len(SHARED))
        for generals in itertools.product(range(3),range(3,6),range(6,9)):
            selected={r[0] for r in UNITS if r[3] in generals}
            self.assertEqual({r[0] for r in units.selected_items(generals,'individual_shared')},
                             {r[0] for r in SHARED if selected.intersection(r[3])})

    def test_hero_shares_without_giving_other_routes_or_prerequisites(self):
        from test_individual_units import IndividualTests
        unit=IndividualTests().unit()
        exact=next(r for r in UNITS if r[2]=='Tank_ChinaInfantryTankHunter')
        shared=next(r for r in SHARED if exact[0] in r[3])
        owned={shared[2],'Shared_WarFactoriesArmsDealers'}
        has=lambda key,player:key in owned
        self.assertTrue(units.can_field(has,1,unit,Route('China','Tank',native_science_has=lambda _:True),mode='individual_shared'))
        self.assertFalse(units.can_field(has,1,unit,Route('USA','Laser',native_science_has=lambda _:True),mode='individual_shared'))
        self.assertFalse(units.can_field(has,1,unit,Route('China','Tank',native_science_has=lambda _:False),mode='individual_shared'))
        owned.remove('Shared_WarFactoriesArmsDealers')
        self.assertFalse(units.can_field(has,1,unit,Route('China','Tank',native_science_has=lambda _:True),mode='individual_shared'))
        hero=next(r for r in SHARED if 'unit.AirF_AmericaInfantryColonelBurton' in r[3])
        self.assertEqual(len(hero[3]),3)
        toxin=next(r[0] for r in UNITS if r[2]=='Chem_GLAInfantryTunnelDefender')
        ordinary=next(r[0] for r in UNITS if r[2]=='Demo_GLAInfantryTunnelDefender')
        self.assertFalse(any(toxin in r[3] and ordinary in r[3] for r in SHARED))

    def test_all_native_properties_and_abilities_are_compared(self):
        sets={'A':'1 = Fire\n2 = Power','B':'1 = Fire\n2 = Power'}
        buttons={'Fire':'Command = ATTACK_MOVE','Power':'Command = SPECIAL_POWER\nScience = SCIENCE_Test'}
        body='Side = A\nBuildCost = 100\nBuildTime = 10\nPrerequisites\n Object = BarracksA\nEnd\nBody = ActiveBody Tag\n MaxHealth = 100\nEnd\nWeapon = Rifle\nCommandSet = A\n'
        changed=body.replace('Side = A','Side = B').replace('100\nBuildTime','200\nBuildTime').replace('BarracksA','BarracksB').replace('CommandSet = A','CommandSet = B')
        self.assertEqual(signature(body,sets,buttons),signature(changed,sets,buttons))
        for old,new in [('MaxHealth = 100','MaxHealth = 110'),('Weapon = Rifle','Weapon = Toxin'),('Body = ActiveBody','Body = Hive')]:
            self.assertNotEqual(signature(body,sets,buttons),signature(body.replace(old,new),sets,buttons))
        different=copy.deepcopy(buttons);different['Power']+='\nUpgrade = Stronger'
        self.assertNotEqual(signature(body,sets,buttons),signature(body,sets,different))

    def test_registry_reserves_old_membership_and_source_reproduces(self):
        retail=REPO.parent.parent/'46e5/GeneralsAP/build/win32-vcpkg-playtest/GeneralsMD/Release'
        if not (retail/'INIZH.big').is_file():self.skipTest('Pinned retail input unavailable')
        registry=read(REPO/'Data/Archipelago/contracts/shared_units_registry.json')
        sources=inspect(retail)
        kept,body,pin=catalog(UNITS,sources,registry)
        self.assertEqual(kept,registry);self.assertEqual(pin,CATALOG_HASH)
        for name,text in outputs(kept,body,pin).items():self.assertEqual((REPO/name).read_text(encoding='utf-8'),text)
        kept2,body2,pin2=catalog(tuple(reversed(UNITS)),sources,registry)
        self.assertEqual((kept2,body2,pin2),(kept,body,pin))
        reduced,_,_=catalog(UNITS[1:],sources,registry)
        self.assertTrue(registry['reserved'].items()<=reduced['reserved'].items())
        changed=copy.deepcopy(sources)
        changed[5]['FactionChinaTankGeneral']+='\nProductionVeterancyLevel = Tank_ChinaInfantryTankHunter VETERAN\n'
        reserved,ranked,_=catalog(UNITS,changed,registry)
        self.assertTrue(registry['reserved'].items()<=reserved['reserved'].items())
        self.assertFalse(any('unit.Tank_ChinaInfantryTankHunter' in r[3] and 'unit.Nuke_ChinaInfantryTankHunter' in r[3] for r in ranked['entries']))
        bad=copy.deepcopy(registry);bad['reserved']['duplicate']=next(iter(bad['reserved'].values()))
        with self.assertRaises(ValueError):catalog(UNITS,sources,bad)

    def test_custom_cash_is_versioned_even_with_money_rewards_disabled(self):
        for cash in (1000,2500,10000):
            for enabled in (False,True):
                p=replace(rewards.RewardPolicy(),initial_cash=cash,starting_money_enabled=enabled,unit_unlock_mode='individual_shared')
                fields=rewards.delivery_fields(p)
                self.assertEqual(fields['logicModel'],'generalszh-foundry-shared-cash-v1')
                money=fields['startingMoneyPolicy']
                self.assertEqual((money['initialCash'],money['rewardsEnabled'],money['schemaVersion']),(cash,enabled,2))
                self.assertEqual(p.copy_count('starting_money'),8 if enabled else 0)
        self.assertIsNone(rewards.money_policy(replace(rewards.RewardPolicy(),starting_money_enabled=False)))
        self.assertEqual(rewards.money_policy(rewards.RewardPolicy())['schemaVersion'],1)

    def test_custom_cash_does_not_qualify_an_opening(self):
        from _foundry_offline import reward_openings
        bundle=c.compile_content(*fixtures())[0]
        self.assertFalse(reward_openings.access(bundle,replace(rewards.RewardPolicy(),initial_cash=2500),'tank',Route('China','Tank'),lambda key,p:True,lambda key,p:99,1))
        self.assertEqual(reward_openings.PROVEN_OPENINGS,())
        from _foundry_offline.foundry_readiness import seed_readiness
        report=seed_readiness(bundle,(0,3,6),reward_policy=replace(rewards.RewardPolicy(),initial_cash=2500,unit_unlock_mode='individual_shared'))
        self.assertEqual(len(report['openingRuleGaps']),8)
        self.assertFalse(report['readyForGeneration'])

    def test_all_24_cash_actions_match_actual_maps(self):
        from archipelago_tank_mission import map_reader
        from archipelago_inspect_tank_scripts import sides_and_scripts
        donor=REPO.parent.parent/'46e5/GeneralsAP'
        if not (donor/'scripts/archipelago_generate_combat_lab_map.py').is_file():
            self.skipTest('Archived 46e5 map reader script unavailable')
        reader=map_reader(donor)
        header=(REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic/APMoneyOpening.h').read_text()
        rows=re.findall(r'\{"(\w+)","([^"]+)","([^"]+)","([^"]+)"\}',header)
        names={'tank':'GC_TankGeneral','air_force':'GC_AirGeneral','toxin':'GC_ChemGeneral','boss':'GC_ChinaBoss',
               'laser':'GC_LaserGeneral','nuke':'GC_NukeGeneral','stealth':'GC_Stealth','superweapon':'GC_SuperWeaponsGeneral'}
        self.assertEqual({r[0] for r in rows},set(names))
        for key,*scripts in rows:
            _,lists,_=sides_and_scripts(reader,(REPO/'tools/cluster-editor/public/maps'/f'{names[key]}.map').read_bytes())
            for title,amount in zip(scripts,(16000,13000,10000)):
                found=[(row,a) for group in lists for row in group for a in row['actions']
                       if row['name']==title and a['name']=='PLAYER_SET_MONEY' and a['parameters'][0]['text'] in ('ThePlayer','<Local Player>')]
                self.assertEqual(len(found),1,(key,title))
                row,action=found[0]
                self.assertTrue(row['active'] and row['oneShot'] and row.get('groupActive',True))
                self.assertEqual(action['parameters'][1]['integer'],amount)


if __name__=='__main__':unittest.main()
