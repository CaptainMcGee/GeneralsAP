"""Source facts about Challenge openings; no game, script execution or qualification."""
import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import re

from archipelago_audit_opening_money import audit as audit_economy, field
from archipelago_build_foundry import REPO, load_compiler
from archipelago_generate_shared_units import inspect
from archipelago_integration_snapshot import sha
from archipelago_inspect_tank_scripts import sides_and_scripts
from archipelago_tank_mission import archive_member, campaign_mission, map_reader, persona
from archipelago_verify_offline_path import write_new
from wnd_workbench import parse_big_index

MAPS = {'air_force':'GC_AirGeneral', 'toxin':'GC_ChemGeneral', 'boss':'GC_ChinaBoss',
    'laser':'GC_LaserGeneral', 'nuke':'GC_NukeGeneral', 'stealth':'GC_Stealth',
    'superweapon':'GC_SuperWeaponsGeneral', 'tank':'GC_TankGeneral'}
MONEY_SCRIPTS = {
    'tank':('Give_Player $_EASY','Give_Player $_NORM','Give_Player $_HARD'),
    'air_force':('Give Player $_EASY','Give Player $_MEDIUM','Give Player $_HARD'),
    'toxin':('Give Money - EASY','Give Money - MEDIUM','Give Money - HARD'),
    'boss':('Setup supply money (E)','Setup supply money (N)','Setup supply money (H)'),
    'laser':('Setup Docks E','Setup Docks N','Setup Docks H'),
    'nuke':('Give Player $_EASY','Give Player $_NORM','Give Player $_HARD'),
    'stealth':('Player_Staring Cash - EASY','Player_Staring Cash - MEDIUM','Player_Staring Cash - HARD'),
    'superweapon':('Player_Staring Cash - EASY','Player_Staring Cash - MEDIUM','Player_Staring Cash - HARD'),
}
LOCAL = ('ThePlayer','<Local Player>')


def unconditional(row):
    return (row.get('active') is True and row.get('oneShot') is True
        and row.get('groupActive',True) is True and not row.get('subroutine')
        and not row.get('groupSubroutine') and row.get('delaySeconds') == 0
        and row.get('conditionsAny') == [[{'name':'CONDITION_TRUE','numericType':3,'parameters':[]}]])


def local_money(action):
    p = action.get('parameters',[])
    return (action.get('name') in ('PLAYER_SET_MONEY','PLAYER_GIVE_MONEY') and len(p) == 2
        and p[0].get('type') == 11 and p[0].get('text') in LOCAL)


def check_cash(map_key, scripts):
    rows = []
    for index, (title, amount) in enumerate(zip(MONEY_SCRIPTS[map_key],(16000,13000,10000))):
        matches = [r for r in scripts if r['name'] == title]
        if len(matches) != 1:
            raise ValueError('Missing/ambiguous opening cash script: '+map_key+'/'+title)
        row = matches[0]
        writes = [a for a in row['actions'] if local_money(a) and a['name']=='PLAYER_SET_MONEY']
        flags = [row.get(key) for key in ('easy','normal','hard')]
        if (not unconditional(row) or flags != [i==index for i in range(3)] or row.get('elseActions')
                or len(writes) != 1 or writes[0]['parameters'][1].get('type') != 0
                or writes[0]['parameters'][1].get('integer') != amount):
            raise ValueError('Unresolved opening cash semantics: '+map_key+'/'+title)
        rows.append({'difficulty':('easy','normal','hard')[index], 'script':title,
            'nativeInitialCash':amount, 'conditions':'unconditional_once_on_matching_game_difficulty'})
    # A different local SET_MONEY could invalidate the once-only substitution.
    extra = [r['name'] for r in scripts for a in r['actions']+r['elseActions']
        if local_money(a) and a['name']=='PLAYER_SET_MONEY' and r['name'] not in MONEY_SCRIPTS[map_key]]
    if extra:
        raise ValueError('Additional local money reset needs review: '+repr(extra))
    return rows


def script_summary(row, action, branch):
    return {'script':row['name'], 'group':row['group'], 'branch':branch,
        'active':row['active'], 'groupActive':row.get('groupActive',True),
        'difficultyFlags':{k:row[k] for k in ('easy','normal','hard')},
        'delaySeconds':row['delaySeconds'], 'oneShot':row['oneShot'],
        'subroutine':row['subroutine'], 'conditions':row['conditionsAny'], 'action':action,
        'executed':False}


def geometry(body):
    return {key:field(body,key) for key in ('Geometry','GeometryMajorRadius','GeometryMinorRadius',
        'GeometryOffset','AdditionalGeometry') if field(body,key) is not None}


def supplies(objects, definitions, duplicates, start, scripts):
    candidates = []
    for obj in objects:
        body = definitions.get(obj['template'],'')
        # A name containing "Supply" is not evidence of a gatherable resource.
        if (obj['template'] in duplicates or 'SUPPLY_SOURCE' not in (field(body,'KindOf') or '').split()
                or not re.search(r'Behavior\s*=\s*SupplyWarehouseDockUpdate\b',body)):
            continue
        props = obj['properties']
        if (props.get('objectEnabled') is not True or props.get('objectInitialHealth',0) <= 0
                or props.get('exportWithScript') is True):
            continue
        if not all(math.isfinite(obj[axis]) for axis in ('x','y')):
            raise ValueError('Non-finite supply position')
        names = {props.get('objectName'),props.get('uniqueID')} - {None,''}
        edits = [script_summary(row,a,branch) for row in scripts
            for branch in ('actions','elseActions') for a in row[branch]
            if a['name']=='WAREHOUSE_SET_VALUE' and a['parameters']
            and a['parameters'][0].get('text') in names]
        candidates.append({'template':obj['template'], 'x':obj['x'], 'y':obj['y'],
            'objectName':props.get('objectName'), 'uniqueId':props.get('uniqueID'),
            'ownerTeam':props.get('originalOwner'),
            'distanceFromStart':math.hypot(obj['x']-start['x'],obj['y']-start['y']),
            'startingBoxesDefinition':field(body,'StartingBoxes'),
            'warehouseValueScripts':edits, 'geometry':geometry(body),
            'collectibleInGameProved':False})
    return sorted(candidates,key=lambda r:(r['distanceFromStart'],r['uniqueId'] or ''))[:3]


def campaign_route(text, campaign, leaf):
    # Distinguish a genuinely missing route from an ambiguous/malformed one.
    block = re.search(r'^Campaign[ \t]+'+re.escape(campaign)+r'\s*\n(.*?)^END\b',text,re.M|re.S|re.I)
    if not block:
        raise ValueError('Missing campaign definition: '+campaign)
    named = [v for v in re.findall(r'^\s*Map\s+([^;\r\n]+)',block[1],re.M|re.I)
        if Path(v.strip().replace('\\','/')).stem.lower()==leaf.lower()]
    if not named:
        return None
    return campaign_mission(text,campaign,leaf)


def unmodified_ini(root, member):
    # This audit does not guess how a newly layered campaign/persona override
    # merges. Such a change must be understood before it can support a route.
    key=member.replace('\\','/').lower()
    if (root/member).exists() or any(name.replace('\\','/').lower()==key
            for name,_,_ in parse_big_index(root/'PatchINI.big')):
        raise ValueError('Campaign/persona override requires explicit review: '+member)
    return archive_member(root/'INIZH.big',member).decode('cp1252')


def audit(root, donor, map_directory):
    load_compiler()
    from _foundry_offline.economy_openings import STARTS
    sources=inspect(root)
    economy=audit_economy(root,sources)
    inputs=[root/'MapsZH.big',*map_directory.glob('GC_*.map'),Path(__file__),
        donor/'scripts/archipelago_generate_combat_lab_map.py',
        REPO/'scripts/archipelago_inspect_tank_scripts.py',
        REPO/'scripts/archipelago_tank_mission.py',
        REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic/APMoneyOpening.h',
        REPO/'GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ChallengeMenu.cpp',
        REPO/'GeneralsMD/Code/GameEngine/Source/Common/RTS/ResourceGatheringManager.cpp',
        REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/DockUpdate/SupplyWarehouseDockUpdate.cpp']
    pins={str(p.resolve()):sha(p) for p in inputs}
    native_rows=re.findall(r'\{"(\w+)","([^"]+)","([^"]+)","([^"]+)"\}',
        (REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic/APMoneyOpening.h').read_text())
    if len(native_rows)!=len(MONEY_SCRIPTS) or {r[0]:tuple(r[1:]) for r in native_rows}!=MONEY_SCRIPTS:
        raise ValueError('Native opening cash whitelist differs from source audit')
    campaign=unmodified_ini(root,'Data/INI/Campaign.ini')
    challenge=unmodified_ini(root,'Data/INI/ChallengeMode.ini')
    people={r.general:persona(challenge,r.player_template) for r in STARTS}
    reader=map_reader(donor)
    maps=[]
    for key,leaf in sorted(MAPS.items()):
        path=map_directory/(leaf+'.map');raw=path.read_bytes()
        if reader.decompress_ear(raw)!=reader.decompress_ear(archive_member(root/'MapsZH.big',f'Maps/{leaf}/{leaf}.map')):
            raise ValueError('Editor/retail mission mismatch: '+leaf)
        parsed=reader.parse_map(reader.decompress_ear(raw));_,names=reader.toc_maps(parsed.toc)
        chunks=[c for c in parsed.chunks if c.name=='ObjectsList']
        if len(chunks)!=1:raise ValueError('Missing/ambiguous objects: '+leaf)
        objects=reader.parse_objects(chunks[0].data,names)
        starts=[o for o in objects if o['template']=='*Waypoints/Waypoint'
            and o['properties'].get('waypointName')=='Player_1_Start']
        if len(starts)!=1 or not all(math.isfinite(starts[0][axis]) for axis in ('x','y')):
            raise ValueError('Missing/ambiguous/invalid player start: '+leaf)
        start={axis:starts[0][axis] for axis in ('x','y')}
        sides,groups,_=sides_and_scripts(reader,raw)
        placeholders=sum(row.get('playerName')=='ThePlayer' for row in sides)
        if placeholders>1:
            raise ValueError('Ambiguous local-player placeholder: '+leaf)
        scripts=[s for group in groups for s in group]
        cash=check_cash(key,scripts)
        if not placeholders and any(a['parameters'][0]['text']!='<Local Player>' for s in scripts
                for a in s['actions']+s['elseActions'] if local_money(a)):
            raise ValueError('Named local money target without its placeholder: '+leaf)
        funds=[script_summary(s,a,branch) for s in scripts for branch in ('actions','elseActions')
            for a in s[branch] if local_money(a) and a['name']=='PLAYER_GIVE_MONEY']
        routes=[]
        for r in STARTS:
            mission=campaign_route(campaign,people[r.general]['campaign'],leaf)
            routes.append({'general':r.general, 'campaign':people[r.general]['campaign'],
                'mission':mission['mission'] if mission else None, 'campaignRoutePresent':mission is not None,
                'reason': 'Named native campaign entry' if mission else 'No native campaign entry; AP menu refuses this route',
                'minimumEconomyCash':r.minimum_cash, 'liveOpeningProved':False})
        resource=supplies(objects,sources[0],sources[4],start,scripts)
        if not resource:raise ValueError('No enabled source-defined supply candidates: '+leaf)
        maps.append({'mapKey':key, 'mapId':leaf, 'mapPath':str(path.resolve()), 'mapSha256':sha(path),
            'retailEquivalent':True, 'playerStart':start, 'cashAssignments':cash,
            'relationshipSetup':('copy_ThePlayer_placeholder' if placeholders else
                'native_no_placeholder_fallback_neutral_and_PlyrCivilian_exempt'),
            'otherLocalMoneyActions':funds, 'supplies':resource, 'routes':routes,
            'staticChecksOnly':True, 'openingQualified':False})
    # Keep all input archives/loose objects and helper bytes pinned across reads.
    for name,value in sources[3].items():
        pins[str((root/name).resolve())]=value
    if any(not Path(p).is_file() or sha(Path(p))!=h for p,h in pins.items()):
        raise ValueError('Mission-opening input changed during inspection')
    return {'schemaVersion':1, 'kind':'generalsap_mission_opening_source_audit', 'inputHashes':pins,
        'maps':maps, 'economyAudit':economy,
        'startKits':[{**asdict(r),'geometry':geometry(sources[0][r.command_center])} for r in STARTS],
        'summary':{'mapsChecked':len(maps), 'cashAssignmentsChecked':sum(len(m['cashAssignments']) for m in maps),
            'availableCampaignRoutes':sum(r['campaignRoutePresent'] for m in maps for r in m['routes']),
            'unavailableCampaignRoutes':sum(not r['campaignRoutePresent'] for m in maps for r in m['routes']),
            'missionOpeningsQualified':0},
        'liveChecksStillNeeded':['Actual starting Command Center and builder placement',
            'Build power and supply, spawn the free collector and receive a real supply delivery',
            'Collector access, enemy pressure and camp/leash interference on the chosen route',
            'Reduced cash plus real received money items, spending and save/reload without duplicate payouts'],
        'holdWinQualified':False, 'settingsChanged':False, 'authoredLogicChanged':False, 'launchedGame':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('game-root','donor','maps','out'):parser.add_argument('--'+name,required=True,type=Path)
    args=parser.parse_args()
    if args.out.exists() or not args.out.resolve().is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Use a new output within integration build/archipelago')
    result=audit(args.game_root,args.donor,args.maps)
    write_new(args.out,result)
    print(json.dumps(result['summary'],sort_keys=True))


if __name__=='__main__':main()
