"""Generate append-only roster/category/research bindings from pinned native menus."""
import argparse
import importlib.util
import json
from pathlib import Path

from archipelago_build_foundry import REPO, load_compiler, read
from archipelago_audit_reward_catalog import audit, FAMILIES
from archipelago_generate_shared_units import inspect, digest

LABELS=('Air Force','Laser','Superweapon','Tank','Infantry','Nuke','Toxin','Demolition','Stealth')
INFRA={'Upgrade_Radar','Shared_WarFactoriesArmsDealers','Shared_StrategyBuildings',
       'Shared_BaseDefenses','Shared_AirFields','Upgrade_Vehicles'}
ADDONS={'Upgrade_AmericaBattleDrone':(1,1),'Upgrade_AmericaScoutDrone':(1,2),
        'Upgrade_AmericaHellfireDrone':(1,3),'Upgrade_ChinaOverlordBattleBunker':(2,4),
        'Upgrade_ChinaOverlordGattlingCannon':(2,5),'Upgrade_ChinaOverlordPropagandaTower':(2,6),
        'Upgrade_ChinaHelixBattleBunker':(3,7),'Upgrade_Infa_ChinaHelixBattleBunker':(3,7),
        'Upgrade_ChinaHelixGattlingCannon':(3,8),'Upgrade_ChinaHelixPropagandaTower':(3,9)}


def build(root,bundle,previous=None):
    load_compiler()
    from _foundry_offline.production import GENERAL_KEYS
    from _foundry_offline.free_upgrades import UPGRADES
    from _foundry_offline.individual_unit_catalog import UNITS
    from _foundry_offline.item_groups import ITEM_BINDINGS
    report=audit(root,bundle)
    if report['unresolved']:raise ValueError('Unresolved native menu audit')
    old={r.native_name:r for r in UPGRADES}
    reserved=dict((previous or {}).get('upgradeIds',{}))
    for family in sorted(report['families'],key=lambda r:r['id']):
        key=family['id']
        if key in old:reserved.setdefault(key,old[key].id)
        elif key not in reserved:
            reserved[key]=max([270100329,*reserved.values()])+1
    if len(set(reserved.values()))!=len(reserved) or any(not 270100300<=n<270100400 for n in reserved.values()):
        raise ValueError('Upgrade ID range conflict')
    categories=[]
    source=bundle['authoredSource']
    for g in report['generals']:
        general=GENERAL_KEYS.index(g['general'])
        for category in g['unitCategories']:
            members=[]
            for unit in source['unitBuildRules']:
                facts=unit.get('sourceBuildFacts',{})
                if facts.get('status')!='verified' or facts.get('alwaysUnlocked'):continue
                exact=next((r for r in UNITS if r[2]==facts.get('engineLabel') and r[3]==general),None)
                if exact and category in unit.get('sourceUnlockGroupIds',[]):members.append(exact[0])
            if not members:raise ValueError('Category has no ordinary unit members: '+g['general']+':'+category)
            categories.append(dict(key=f'category.{g["general"]}.{category}',
                id=270150000+general*100+ITEM_BINDINGS[category][1]-270100000,
                name=ITEM_BINDINGS[category][0].removeprefix('Shared ')+f' ({LABELS[general]} General)',
                general=general,category=category,members=sorted(set(members))))
    rows=[];effects=[]
    for family in sorted(report['families'],key=lambda r:reserved[r['id']]):
        shared=reserved[family['id']]
        for scope in ('shared','per_general'):
            owners=[None] if scope=='shared' else family['generals']
            for owner in owners:
                general=-1 if owner is None else GENERAL_KEYS.index(owner)
                item_id=shared if general<0 else 270140000+general*100+(shared-270100300)
                key=f'research.{scope}.{owner or "all"}.{family["id"]}'
                name=family['name'] if general<0 else family['name']+f' ({LABELS[general]} General)'
                row=dict(key=key,id=item_id,name=name,scope=scope,general=general,copies=family['copies'],family=family['id'])
                rows.append(row)
                for native in report['rows']:
                    if native['family']!=family['id']:continue
                    for g in native['generals']:
                        if owner is not None and owner!=g:continue
                        index=GENERAL_KEYS.index(g)
                        level=2 if native['nativeUpgrade']=='Upgrade_ChinaSatelliteHackTwo' else 1
                        paths=[p for p in native['paths'] if p['general']==g]
                        targets=sorted({p['producer'] for p in paths}) if native['nativeType']=='OBJECT' else []
                        addon=ADDONS.get(native['nativeUpgrade'],(0,0))
                        effects.append(dict(key=key+f'.level{level}',itemId=item_id,general=index,
                            native=native['nativeUpgrade'],object=native['nativeType']=='OBJECT',
                            targets=targets,addonFamily=addon[0],addonCode=addon[1],
                            level=level,scope=scope))
    # Explicit family/general pairs, never inferred from matching display names.
    unique={}
    for e in effects:
        key=(e['key'],e['general'])
        if key in unique and unique[key]!=e:raise ValueError('Ambiguous native variant: '+str(key))
        unique[key]=e
    body=dict(schemaVersion=1,upgradeIds=reserved,categories=categories,upgrades=rows,
              effects=sorted(unique.values(),key=lambda r:(r['key'],r['general'])),retailHashes=report['retailHashes'])
    body['catalogHash']=digest(body)
    return body


def outputs(body):
    py='# Generated by archipelago_generate_scope_catalog.py; retain reserved IDs.\nCATALOG = '+repr(body)+'\n'
    h=['// Generated by archipelago_generate_scope_catalog.py.\n#pragma once\n#include <string>\nnamespace APRosterCatalog {\n',
       'static const char* const Hash='+json.dumps(body['catalogHash'])+';\n',
       'struct Category{const char* key;int itemId;const char* name;int general;};\nstatic const Category Categories[]={\n']
    cs=['// Generated by archipelago_generate_scope_catalog.py.\nnamespace GeneralsAP.Bridge;\ninternal static class RosterCatalog {\n',
        'internal const string Hash='+json.dumps(body['catalogHash'])+';\n',
        'internal sealed record Category(string Key,int ItemId,string Name,int General);\ninternal static readonly Category[] Categories={\n']
    for r in body['categories']:
        values=','.join(json.dumps(r[k]) for k in ('key','id','name','general'))
        h.append('{'+values+'},\n');cs.append('new('+values+'),\n')
    h.append('};\nstruct Member{const char* unit;const char* category;};\nstatic const Member Members[]={\n')
    for r in body['categories']:
        for member in r['members']:h.append('{'+json.dumps(member)+','+json.dumps(r['key'])+'},\n')
    h.append('};\nstruct Upgrade{const char* key;int itemId;int general;const char* native;bool objectUpgrade;int addonFamily;int addonCode;bool scoped;};\nstatic const Upgrade Upgrades[]={\n')
    cs.append('};\ninternal sealed record Research(string Key,int ItemId,string Name,int General,bool Scoped,int Copies,int[] Generals);\ninternal static readonly Research[] ResearchItems={\n')
    for r in body['upgrades']:
        values=[r['key'],r['id'],r['name'],r['general'],r['scope']=='per_general',r['copies']]
        generals=sorted({e['general'] for e in body['effects'] if e['itemId']==r['id']})
        cs.append('new('+','.join(json.dumps(v) for v in values)+',new[]{'+','.join(map(str,generals))+'}),\n')
    for r in body['effects']:
        values=[r['key'],r['itemId'],r['general'],r['native'],r['object'],r['addonFamily'],r['addonCode'],r['scope']=='per_general']
        h.append('{'+','.join(json.dumps(v) for v in values)+'},\n')
    h.append('};\nstruct Target{const char* key;int general;const char* name;};\nstatic const Target Targets[]={\n')
    for r in body['effects']:
        for name in r['targets']:h.append('{'+','.join(json.dumps(v) for v in (r['key'],r['general'],name))+'},\n')
    h+=['};\ninline const Category* category(const std::string& k){for(const auto& r:Categories)if(k==r.key)return &r;return nullptr;}\n',
        'inline const Upgrade* upgrade(const std::string& k,int g=-1){for(const auto& r:Upgrades)if(k==r.key&&(g<0||g==r.general))return &r;return nullptr;}\n',
        'inline bool target(const Upgrade& r,const std::string& name){for(const auto& t:Targets)if(r.key==std::string(t.key)&&r.general==t.general&&name==t.name)return true;return false;}\n}\n']
    cs+=['};\n}\n']
    return {'vendor/archipelago/overlay/worlds/generalszh/roster_catalog.py':py,
            'GeneralsMD/Code/GameEngine/Include/GameLogic/APRosterCatalog.h':''.join(h),
            'tools/bridge/GeneralsAPBridge/RosterCatalog.g.cs':''.join(cs)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game-root',type=Path,required=True);p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--write',action='store_true');a=p.parse_args()
    previous=None;existing=REPO/'vendor/archipelago/overlay/worlds/generalszh/roster_catalog.py'
    if existing.is_file():
        spec=importlib.util.spec_from_file_location('_previous_roster',existing);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);previous=m.CATALOG
    body=build(a.game_root,read(a.bundle),previous)
    for relative,value in outputs(body).items():
        path=REPO/relative
        if a.write:path.write_text(value,encoding='utf-8',newline='\n')
        elif not path.is_file() or path.read_text()!=value:raise ValueError('Catalog differs: '+relative)
    print(json.dumps(dict(categories=len(body['categories']),researchItems=len(body['upgrades']),nativeEffects=len(body['effects']),catalogHash=body['catalogHash'])))
