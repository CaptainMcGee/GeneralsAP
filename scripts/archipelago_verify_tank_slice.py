"""Actual AP exporter and staged ownership checks; no fill, server or runtime."""
import argparse
from argparse import Namespace
import json
from pathlib import Path
import sys
import types

from archipelago_build_foundry import REPO, read
from archipelago_package_foundry import stage
from archipelago_prepare_tank_slice import verify
from archipelago_verify_offline_path import write_new


def check(proposal, out):
    verify(proposal)
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Use a new integration output directory')
    bundle=read(proposal/'content.proposed.json')
    out.mkdir(parents=True,exist_ok=False)
    stage(bundle,out/'APWorld')
    ap_root=REPO/'build/archipelago/archipelago-worktree'
    sys.path.insert(0,str(ap_root))
    worlds=types.ModuleType('worlds')
    worlds.__path__=[str(out/'APWorld'),str(ap_root/'worlds')]
    sys.modules['worlds']=worlds
    from BaseClasses import MultiWorld
    from worlds.generalszh import GeneralsZHWorld, options
    from worlds.generalszh.constants import GAME_NAME
    from worlds.generalszh.foundry_source import unit_buildable, Route
    from worlds.generalszh.foundry_readiness import seed_readiness
    from worlds.generalszh.optional_promotions import selected_items, BY_ITEM

    source=bundle['authoredSource']
    rules={r['gameCodeLabels'][0]:r for r in source['unitBuildRules'] if len(r['gameCodeLabels'])==1}
    r=rules['AirF_AmericaInfantryRanger'];md=rules['AirF_AmericaInfantryMissileDefender']
    h=rules['AirF_AmericaVehicleHumvee'];t=rules['AirF_AmericaVehicleTomahawk']
    owned=set();route=Route('USA','Air Force');observations=[]

    def observe(label, expected):
        result=[unit_buildable(lambda name,_:name in owned,1,u,route) for u in (r,md,h,t)]
        if result!=expected:raise AssertionError('Staged ownership differs: '+label+' '+str(result))
        observations.append({'stage':label,'ownedItems':sorted(owned),'buildable':dict(zip(('Ranger','Missile Defender','Humvee','Tomahawk'),result))})
    observe('Starter permissions',[True,False,False,False])
    owned.add('Shared_RocketInfantry');observe('Rocket Infantry',[True,True,False,False])
    owned.add('Shared_InfantryVehicles');observe('Humvees without factory',[True,True,False,False])
    owned.add('Shared_WarFactoriesArmsDealers');observe('Humvees and factory',[True,True,True,False])
    owned.add('Shared_Artillery');observe('Tomahawks without technology',[True,True,True,False])
    owned.add('Shared_StrategyBuildings');observe('Tomahawks and technology',[True,True,True,True])
    if any(unit_buildable(lambda name,_:name in owned,1,u,Route('China','Tank')) for u in (r,md,h,t)):
        raise AssertionError('Unrelated general could field Air Force units')
    owned.update(BY_ITEM);observe('Optional promotions do not change these build requirements',[True,True,True,True])

    multi=MultiWorld(1);multi.game[1]=GAME_NAME;multi.player_name={1:'OfflineTankSlice'}
    multi.set_seed(261026);multi.seed_name='OFFLINE-TANK-SLICE-NOT-GENERATED'
    settings=Namespace()
    for name,cls in GeneralsZHWorld.options_dataclass.type_hints.items():
        setattr(settings,name,{1:cls.from_any('shuffled_optional' if name=='general_promotions' else cls.default)})
    multi.set_options(settings);world=multi.worlds[1];world.configure_starter_generals((0,3,6))
    try:world.generate_early()
    except ValueError as error:blocker=str(error)
    else:raise AssertionError('Unqualified Tank component became a generatable seed')
    payload=dict(world.fill_slot_data())
    roots=[u for m in payload['maps'].values() for camp in m['clusters'] for u in camp['units']]
    expected=[u for camp in bundle['camps'] for u in camp['units']]
    if roots!=expected or len(roots)!=22 or len({r['apLocationId'] for r in roots})!=22:
        raise AssertionError('Actual registered exporter changed roots or identities')
    if payload['logicModel']!='generalszh-foundry-optional-promotions-v1' or payload['promotionPolicy']!={'schemaVersion':2,'mode':'shuffled_optional'}:
        raise AssertionError('Actual exporter omitted optional semantics')
    readiness=seed_readiness(bundle,(0,3,6),'shuffled_optional')
    if readiness['readyForGeneration'] or len(readiness['missionRuleGaps'])!=16:
        raise AssertionError('Independent mission requirements were silently qualified')
    payload.update(fixtureOnly=True,notForAPGeneration=True,runtimeCheckOnly=True,launchAuthorized=False)
    write_new(out/'Seed-Slot-Data.fixture.json',payload)
    write_new(out/'ownership-checks.json',{'stages':observations,'physicalBuildingsStillRequired':True,
        'nativeProductionTested':False,'wrongGeneralRejected':True})
    write_new(out/'readiness.json',readiness)
    write_new(out/'verification.json',{'actualWorldExporter':True,'seedGenerated':False,'rootCount':22,
        'threeCampProposalOnly':True,'generationBlocker':blocker,'optionalItemCopies':len(selected_items((0,3,6))),
        'sourceHash':payload['sourceHash'],'combatProfileHash':payload['combatProfileHash'],
        'networkConnected':False,'gameLaunched':False,'productionReady':False})
    print('Actual AP exporter preserved 22 roots and optional policy; staged ownership passed; generation correctly refused.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--proposal',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    args=p.parse_args();check(args.proposal.resolve(),args.out.resolve())
