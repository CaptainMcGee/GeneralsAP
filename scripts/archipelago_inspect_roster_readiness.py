"""Read-only full-roster content/capacity report. Never generate, install or launch."""
import argparse
from collections import Counter
from pathlib import Path
from archipelago_build_foundry import load_compiler,read
from archipelago_verify_offline_path import write_new


def inspect(bundle,camps_per_mission):
    c=load_compiler();c.validate_bundle(bundle)
    from _foundry_offline.roster_scope import CAMP_COUNTS,UNIT_MODES,camps_for_count,upgrade_items
    from _foundry_offline.individual_units import selected_items
    from _foundry_offline.optional_promotions import selected_items as powers
    from _foundry_offline.permanent_rewards import (RewardPolicy, REWARD_ITEMS, RETIRED_REWARD_FAMILIES,
        STANDARD_STARTING_MONEY_CAP, current_world_economy)
    from _foundry_offline.constants import MAP_SLOTS
    from _foundry_offline.foundry_readiness import seed_readiness
    from _foundry_offline.mission_readiness import camp_context_review_issue
    if type(camps_per_mission) is not int or camps_per_mission not in CAMP_COUNTS:raise ValueError('Choose 6-9 camps per mission')
    generals=tuple(range(9))
    policy=current_world_economy(RewardPolicy(initial_cash=5000,
        starting_money_cap=STANDARD_STARTING_MONEY_CAP, supply_economy_enabled=True, supply_economy_version=2))
    buffs=sum(policy.copy_count(k) for k in REWARD_ITEMS if k not in RETIRED_REWARD_FAMILIES)
    current=Counter(r['mapKey'] for r in bundle['camps'])
    review_issues = {key: f'Only {current[key]} placed camps available' for key in MAP_SLOTS
                     if current[key] < camps_per_mission}
    if not review_issues:
        selected = camps_for_count(bundle, camps_per_mission)
        for key in MAP_SLOTS:
            issue = camp_context_review_issue(bundle, key, camp_count=camps_per_mission, camps=selected)
            if issue is not None:
                review_issues[key] = issue
    choices=[]
    for mode in UNIT_MODES:
        unit_count=9 if mode=='grouped' else len(selected_items(generals,mode))
        for upgrades in ('shared','per_general'):
            count=7+6+unit_count+len(powers(generals))+buffs+sum(r['copies'] for r in upgrade_items(generals,upgrades))
            checks=8*camps_per_mission*8+7
            choices.append(dict(units=mode,upgrades=upgrades,catalogItemCeiling=count,
                illustrativeChecksAtEightRootsPerCamp=checks,difference=checks-count,
                generationAttempted=False))
    # Default no-explicit-starter inspection already reviews all nine without
    # inventing inventory or bypassing strict qualification.
    readiness=seed_readiness(bundle)
    return dict(schemaVersion=1,kind='generalsap_roster_scope_readiness',sourceHash=bundle['sourceHash'],
        catalogMathOnly=True,placements={key:dict(available=current[key],requested=camps_per_mission,
            missing=max(0,camps_per_mission-current[key])) for key in MAP_SLOTS},choices=choices,
        actualRootCount=sum(len(r['units']) for r in bundle['camps']),strictReadiness=readiness,
        selectedCampReview=dict(ready=not review_issues, issues=review_issues),
        notes=['Actual generation uses actual root counts, not this eight-root illustration.',
               'Catalog ceilings assume all applicable research, optional promotions and default permanent caps.',
               'Missing mission/counter/placement proof remains blocking; no content or inventory was supplied to bypass it.'],
        gameLaunched=False,generatedSeed=False)


if __name__=='__main__':
    import json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--content',type=Path,required=True)
    p.add_argument('--camps-per-mission',type=int,required=True);p.add_argument('--out',type=Path)
    a=p.parse_args();result=inspect(read(a.content),a.camps_per_mission)
    if a.out:write_new(a.out,result)
    print(json.dumps(dict(placements=result['placements'],choices=result['choices'],
        selectedCampReview=result['selectedCampReview'],strictBlockers=len(result['strictReadiness']['blockers'])),indent=2))
