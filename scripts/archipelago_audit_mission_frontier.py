"""Explain the saved inventory against old and corrected mission composition offline."""
import argparse
from collections import Counter
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_verify_offline_path import write_new


def audit(bundle, saved, slot):
    load_compiler().validate_bundle(bundle)
    from _foundry_offline import authoring_playtest as play
    from _foundry_offline.foundry_source import GENERAL_ROUTES, Route, mission_alternative_access
    from _foundry_offline.production import GENERAL_KEYS
    from _foundry_offline.item_groups import ITEM_BINDINGS
    from _foundry_offline.constants import MAP_SLOTS, VICTORY_MEDAL_ITEM_NAMES
    from _foundry_offline.permanent_rewards import REWARD_ITEMS, RewardPolicy
    if saved['seedId']!=slot['seedId'] or saved['slotName']!=slot['slotName']:
        raise ValueError('Saved inventory and seed differ')
    owned=Counter({ITEM_BINDINGS[k][0]:1 for k in saved['unlockedGroupIds'] if k in ITEM_BINDINGS})
    owned.update(VICTORY_MEDAL_ITEM_NAMES[k] for k in saved['receivedVictoryMedals'])
    for kind, receipts in saved.get('receivedWorkRewards',{}).items():
        owned[REWARD_ITEMS[kind][0]]=len(receipts)
    for kind, receipts in saved.get('receivedUnitSupport',{}).items():
        owned[REWARD_ITEMS[kind][0]]=len(receipts)
    owned[REWARD_ITEMS['starting_money'][0]]=len(saved.get('receivedMoneySequences',[]))
    start=slot['startingMoneyPolicy']; work=slot['workRewardPolicy']; support=slot['unitSupportPolicy']
    policy=RewardPolicy(initial_cash=start['initialCash'],starting_money_step=start['step'],
        starting_money_cap=start['cap'],starting_money_enabled=start['rewardsEnabled'],
        **{kind+'_'+key:work[kind][key] for kind in ('production','repairs') for key in ('enabled','step','cap')},
        **{kind+'_enabled':support[kind]['enabled'] for kind in ('infantry_discount','vehicle_discount','aircraft_discount','capture')},
        discount_step=support['vehicle_discount']['step'],discount_cap=support['vehicle_discount']['cap'],
        capture_step=support['capture']['step'],capture_cap=support['capture']['cap'])
    if any(support[k]['step']!=policy.discount_step or support[k]['cap']!=policy.discount_cap
            for k in ('infantry_discount','aircraft_discount')):
        raise ValueError('Nonuniform discount settings cannot be reconstructed')
    has=lambda key,_:owned[ITEM_BINDINGS[key][0] if key in ITEM_BINDINGS else key]>0
    count=lambda key,_:owned[key]
    rows=[]
    for map_key in MAP_SLOTS:
        for index in slot['starterGenerals']:
            general=GENERAL_KEYS[index]; route=Route(*GENERAL_ROUTES[general],native_science_has=lambda _:False)
            before=mission_alternative_access(bundle['authoredSource'],map_key,'win',route,has,1)
            hold=play.mission_access(bundle,policy,map_key,'hold',route,has,1,count=count)
            win=play.mission_access(bundle,policy,map_key,'win',route,has,1,count=count)
            rows.append(dict(mission=map_key,general=general,oldWinRow=before,correctedHold=hold,correctedWin=win))
    if any(r['correctedWin'] and not r['correctedHold'] for r in rows):
        raise ValueError('Win still bypasses Hold')
    return dict(kind='generalsap_saved_frontier_regression',schemaVersion=1,
        seedId=slot['seedId'],sourceHash=bundle['sourceHash'],bundleHash=bundle['bundleHash'],
        inventory=dict(sorted(owned.items())),rows=rows,
        falsePositiveOldWinRows=[r for r in rows if r['oldWinRow'] and not r['correctedHold']],
        legacyCatalogStillLocked=not any(r['correctedWin'] for r in rows),
        limitation='Corrected legacy composition only; does not admit new resource-aware plans or tactical success',
        modifiedPlayedSeed=False,launchedGame=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('bundle','state','slot','out'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Fresh output required')
    result=audit(read(args.bundle),read(args.state),read(args.slot));write_new(args.out,result)
    print('Old false-positive Win rows:',len(result['falsePositiveOldWinRows']),
          '; corrected legacy lock remains:',result['legacyCatalogStillLocked'])
