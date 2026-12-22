"""Clearly synthetic content for contract checks; never a placement/gameplay proposal."""
from copy import deepcopy
from test_foundry_content import c,fixtures


def scope_policy(units='grouped',upgrades='shared',roster='all_nine',camps=6):
    from _foundry_offline.roster_catalog import CATALOG
    return dict(schemaVersion=1,roster=roster,units=units,upgrades=upgrades,
                campsPerMission=camps,catalogHash=CATALOG['catalogHash'])


def bundle(camps=9):
    from _foundry_offline.constants import MAP_SLOTS,cluster_unit_location_id,cluster_runtime_key
    b,_=c.compile_content(*fixtures());source=b['authoredSource']
    original=deepcopy(b['camps'][0]);cluster=deepcopy(source['clusters'][0]);rule=deepcopy(source['clusterAccessRules'][0])
    source['unitBuildRules'][0]['sourceUnlockGroupIds']=['Shared_RocketInfantry']
    b['camps']=[];source['clusters']=[];source['clusterAccessRules']=[]
    source['missions']=[dict(id=m,mapKey=m) for m in MAP_SLOTS]
    b['identityRegistry']['camps']={}
    for m in MAP_SLOTS:
        for index in range(camps):
            key=f'SYNTHETIC.{m}.{index}'
            authored=deepcopy(cluster);authored['id']=key;authored['enemyUnits'][0]['count']=8
            access=deepcopy(rule);access.update(clusterId=key,missionId=m);access['enemyUnits'][0]['count']=8
            source['clusters'].append(authored);source['clusterAccessRules'].append(access)
            camp=deepcopy(original);camp.update(clusterId=key,mapKey=m,clusterKey=f'c{index:02d}',label=key)
            camp['units']=[];roots={}
            for n in range(1,9):
                root=deepcopy(original['units'][0]);rid='enemy_family#'+str(n);roots[rid]=n
                root.update(rootId=rid,unitKey=f'u{n:02d}',apLocationId=cluster_unit_location_id(m,index,n),runtimeKey=cluster_runtime_key(m,index,n))
                camp['units'].append(root)
            b['identityRegistry']['camps'][key]=dict(index=index,mapKey=m,roots=roots)
            b['camps'].append(camp)
    b['sourceHash']=c.digest(source)
    b['validation'].update(campCount=len(b['camps']),rootCount=8*len(b['camps']))
    b['bundleHash']=c.digest({k:v for k,v in b.items() if k!='bundleHash'})
    c.validate_bundle(b)
    return b


def with_camp_reviews(content, pack=None, counts=(6, 7, 8, 9)):
    from archipelago_review_camp_counts import review
    from test_mission_readiness import seal

    content = deepcopy(content)
    if pack is None:
        from _foundry_offline.mission_readiness import KIND
        pack = dict(kind=KIND, schemaVersion=1, nativeDifficulty='normal',
                    mechanics=dict(templates={}), plans=[])
    rules = deepcopy(pack)
    rules['sourceHash'] = content['sourceHash']
    content['missionRules'] = seal(rules)
    content['bundleHash'] = c.digest({k:v for k,v in content.items() if k!='bundleHash'})
    return review(content, content['bundleHash'], counts)


def reviewed_bundle():
    return with_camp_reviews(bundle())


def slot(units='grouped_per_general',upgrades='per_general',roster='all_nine'):
    from dataclasses import replace
    from _foundry_offline.roster_scope import select_camps,upgrade_policy
    from _foundry_offline.permanent_rewards import RewardPolicy
    scope=scope_policy(units,upgrades,roster)
    b=bundle()
    # Use the actual compiled combat profile, while retaining wholly synthetic camps.
    from archipelago_build_foundry import REPO,read
    profile=read(REPO/'Data/Archipelago/contracts/foundry_combat_profile.json')
    b['combatProfile']=profile['profile'];b['combatProfileHash']=profile['combatProfileHash']
    for camp in b['camps']:camp['tierScaling']=deepcopy(profile['profile']['scaling']['gameDifficulty']['medium'][camp['tier']])
    b['bundleHash']=c.digest({k:v for k,v in b.items() if k!='bundleHash'})
    b=select_camps(with_camp_reviews(b, counts=(scope['campsPerMission'],)),scope)
    result=c.build_seed_data(b,'SYNTHETIC-ROSTER-CONTRACT','OfflineOnly','not-a-live-session',
        starter_generals=tuple(range(9)) if roster=='all_nine' else (0,3,6),scope_policy=scope,
        upgrade_policy=upgrade_policy(scope),reward_policy=replace(RewardPolicy(),unit_unlock_mode=units).to_dict(),
        promotion_policy={'schemaVersion':2,'mode':'shuffled_optional'})
    result.update(fixtureOnly=True,notForAPGeneration=True,launchAuthorized=False)
    return result
