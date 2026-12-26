"""Real AP hooks and .apworld import. Synthetic content, not production generation."""
import pathlib as _pathlib, sys as _sys
for _p in (str(_pathlib.Path(__file__).resolve().parent), str(_pathlib.Path(__file__).resolve().parents[1])):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from test_foundry_content import c
from test_foundry_registered_world import synthetic_bundle, stage, AP_ROOT
from _foundry_offline.permanent_rewards import RewardPolicy, PoolMismatch, STANDARD_STARTING_MONEY_CAP
from _foundry_offline.reward_pool import plan_pool


def package_bundle(mode='grouped', before=None, traps=0, cash=-1):
    p=RewardPolicy(unit_unlock_mode=mode,trap_percent=traps,initial_cash=cash,
                   starting_money_cap=2000 if cash==-1 else STANDARD_STARTING_MONEY_CAP,
                   supply_economy_enabled=True,supply_economy_version=2)
    def transform(source):source['unitBuildRules'][0]['sourceUnlockGroupIds']=['Shared_RocketInfantry']
    count=6
    for _ in range(10):
        bundle=synthetic_bundle(root_count=count,source_transform=transform)
        try:plan_pool(bundle,p,(0,3,6),precollected=before)
        except PoolMismatch as error:count=error.report['itemCount']-7
        else:return bundle
    raise ValueError('No exact bounded synthetic pool count')


def worker(package,output,mode,traps=0,cash=-1):
    sys.path.insert(0,str(AP_ROOT))
    worlds=types.ModuleType('worlds');worlds.__path__=[str(package),str(AP_ROOT/'worlds')];sys.modules['worlds']=worlds
    from BaseClasses import MultiWorld, CollectionState
    from worlds.generalszh import GeneralsZHWorld
    from worlds.generalszh import options
    from worlds.generalszh.reward_options import UnitUnlockMode
    from worlds.generalszh.constants import GAME_NAME, VICTORY_MEDAL_ITEM_NAMES, mission_location_name
    from worlds.generalszh.regions import MAIN_TO_BOSS_ENTRANCE
    from worlds.generalszh.individual_unit_catalog import UNITS
    from argparse import Namespace
    multi=MultiWorld(1);multi.game[1]=GAME_NAME;multi.player_name={1:'SyntheticPoolTester'};multi.set_seed(34567);multi.seed_name='SyntheticPermanentPool'
    args=Namespace()
    for name,option in GeneralsZHWorld.options_dataclass.type_hints.items():setattr(args,name,{1:option.from_any(option.default)})
    # Preserve this pre-entry synthetic pool and its exact item/check budget.
    args.mission_entry_mode[1]=options.MissionEntryMode.from_any('legacy')
    args.reward_mode[1]=options.RewardMode.from_any('permanent')
    args.unit_unlock_mode[1]=UnitUnlockMode.from_any(mode)
    args.trap_percent[1]=GeneralsZHWorld.options_dataclass.type_hints['trap_percent'].from_any(traps)
    args.initial_cash[1]=GeneralsZHWorld.options_dataclass.type_hints['initial_cash'].from_any(cash)
    multi.set_options(args);world=multi.worlds[1];world.configure_starter_generals((0,3,6))
    try:world.generate_early()
    except ValueError as error:assert 'Independent mission Hold/Win' in str(error),str(error)
    else:raise AssertionError('Unqualified missions admitted a production seed')
    # Actual component hooks after the intentionally failed production preflight.
    world.create_regions();world.create_items();world.set_rules()
    pool,report=world.require_reward_pool()
    assert len(multi.itempool)==len(pool)==len(multi.get_unfilled_locations(1))
    assert 'Supply Cache' not in pool and not multi.precollected_items[1]
    assert all(item.code==world.item_name_to_id[item.name] for item in multi.itempool)
    assert all(not item.advancement for item in multi.itempool if item.name in ('Progressive Starting Money','Progressive Production'))
    roots=[loc for loc in multi.get_locations(1) if loc.address and loc.address>=270010000]
    state=CollectionState(multi);assert all(not loc.access_rule(state) for loc in roots)
    if mode!='grouped':
        state.collect(world.create_item('Shared Rocket Infantry'),prevent_sweep=True)
        assert all(not loc.access_rule(state) for loc in roots)
        exact=next(r[4] for r in UNITS if r[2]=='Tank_ChinaInfantryTankHunter')
        if mode=='individual_shared':
            from worlds.generalszh.shared_unit_catalog import UNITS as shared
            key=next(r[0] for r in UNITS if r[2]=='Tank_ChinaInfantryTankHunter')
            exact=next(r[2] for r in shared if key in r[3])
        state.collect(world.create_item(exact),prevent_sweep=True)
    else:state.collect(world.create_item('Shared Rocket Infantry'),prevent_sweep=True)
    assert all(loc.access_rule(state)==(cash==-1) for loc in roots) # No unproved low-cash opening.
    for name in VICTORY_MEDAL_ITEM_NAMES.values():state.collect(world.create_item(name),prevent_sweep=True)
    assert world.get_entrance(MAIN_TO_BOSS_ENTRANCE).access_rule(state)
    assert not world.get_location(mission_location_name('boss')).access_rule(state)
    assert not multi.completion_condition[1](state)
    try:world.get_filler_item_name()
    except ValueError:pass
    else:raise AssertionError('Capped mode supplied unbounded filler')
    slot=world.fill_slot_data()
    assert slot['logicModel']=='generalszh-foundry-supply-economy-v2' and slot['candidateOnly']
    money=slot['startingMoneyPolicy']
    assert money['cap']==(2000 if cash==-1 else 10000) and slot['supplyEconomyPolicy']['id']=='supply-economy-v2:5:30:40:80'
    assert money['schemaVersion']==(3 if cash==-1 else 2)
    assert pool.count('Progressive Starting Money')*500==money['cap']
    assert pool.count('Progressive Supply Income')==6 and pool.count('Progressive Supply Reserve')==2
    assert ('unitUnlockPolicy' in slot)==(mode!='grouped')
    output.write_text(json.dumps(slot,sort_keys=True),encoding='utf-8')
    output.with_name('pool-'+mode+'.json').write_text(json.dumps({'report':report,'pool':[{'name':item.name,'id':item.code} for item in multi.itempool]},sort_keys=True),encoding='utf-8')
    world.options.production_cap.value=125
    try:world.fill_slot_data()
    except ValueError:pass
    else:raise AssertionError('Reward settings changed after generation started')
    from worlds.generalszh.shared_unit_catalog import UNITS as shared
    old=MultiWorld(1);old.game[1]=GAME_NAME;old.player_name={1:'OldModeNegativeControl'};old.set_seed(123)
    old_args=Namespace()
    for name,option in GeneralsZHWorld.options_dataclass.type_hints.items():setattr(old_args,name,{1:option.from_any(option.default)})
    old_args.start_inventory[1]=GeneralsZHWorld.options_dataclass.type_hints['start_inventory'].from_any({shared[0][2]:1})
    old.set_options(old_args)
    try:old.worlds[1].generate_early()
    except ValueError as error:assert 'permanent-mode item' in str(error),str(error)
    else:raise AssertionError('Existing mode admitted a shared-unit entitlement')


class RegisteredRewardTests(unittest.TestCase):
    def test_actual_world_options_items_rules_and_packaged_export(self):
        for mode,traps,cash in (('grouped',0,5000),('grouped',0,-1),('individual_general',0,-1),('individual_general',5,-1),('individual_shared',0,-1),('individual_shared',5,-1)):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as temp:
                root=Path(temp);stage(package_bundle(mode,traps=traps,cash=cash),root/'package')
                for package in (root/'package',root/'package/generalszh.apworld'):
                    result=subprocess.run([sys.executable,'-B',__file__,'--worker',str(package),str(root/'slot.json'),mode,str(traps),str(cash)],capture_output=True,text=True,timeout=60)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertEqual(json.loads((root/'slot.json').read_text())['version'],3)


if __name__=='__main__':
    if len(sys.argv)==7 and sys.argv[1]=='--worker':worker(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],int(sys.argv[5]),int(sys.argv[6]))
    elif len(sys.argv)==6 and sys.argv[1]=='--worker':worker(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],int(sys.argv[5]))
    elif len(sys.argv)==5 and sys.argv[1]=='--worker':worker(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    else:unittest.main()
