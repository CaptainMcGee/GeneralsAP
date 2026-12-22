"""Read-only category checks against the same pinned retail archives as AP build witnesses."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wnd_workbench import parse_big_index
from test_archipelago_general_sources import ARCHIVE_HASHES


def definition_blocks(text, kind):
    """INI overrides replace named definitions, not the whole earlier file."""
    pattern=(r'^[ \t]*'+re.escape(kind)+r'[ \t]+(\w+)[ \t]*(?:;[^\n]*)?\n'
             r'(.*?)^[ \t]*End[ \t]*(?:;[^\n]*)?$')
    return dict(re.findall(pattern,text.replace('\r',''),re.M|re.S|re.I))


def field_values(body, key):
    return [value.strip() for value in re.findall(
        r'^[ \t]*'+re.escape(key)+r'[ \t]*=[ \t]*([^;\n]+)',body,re.M|re.I)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-root',required=True,type=Path)
    parser.add_argument('--source',required=True,type=Path)
    args=parser.parse_args()
    objects={};pins={};texts=[]
    def merge(text):
        for match in re.finditer(r'^(Object|ObjectReskin)[ \t]+(\w+)(?:[ \t]+([^\s;]+))?[^\n]*\n(.*?)^End[ \t]*(?:;[^\n]*)?$',text.replace('\r',''),re.M|re.S|re.I):
            kind,name,parent,body=match.groups();old=objects.get(name,('', ''))
            objects[name]=(parent if kind.lower()=='objectreskin' else old[0],old[1]+'\n'+body)
    for filename,digest in ARCHIVE_HASHES.items():
        archive=args.game_root/filename;raw=archive.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Unqualified retail input: '+filename)
        pins[filename]=digest
        for name,offset,size in parse_big_index(archive):
            key=name.replace('\\','/').lower();text=raw[offset:offset+size].decode('cp1252')
            if '/object/' in key:merge(text)
            elif key in ('data/ini/commandbutton.ini','data/ini/commandset.ini'):texts.append((key,text))
    for path in sorted((args.game_root/'Data/INI/Object').rglob('*.ini')):
        raw=path.read_bytes();pins[path.relative_to(args.game_root).as_posix()]=hashlib.sha256(raw).hexdigest();merge(raw.decode('cp1252'))
    def kinds(name,seen=()):
        if name not in objects or name in seen:raise ValueError('Missing/cyclic object: '+name)
        parent,body=objects[name];values=re.findall(r'^\s*KindOf\s*=\s*([^;\n]+)',body,re.M)
        return set(values[-1].split()) if values else kinds(parent,(*seen,name)) if parent else set()
    for filename in ('CommandButton.ini','CommandSet.ini'):
        path=args.game_root/'Data/INI'/filename
        if path.is_file():
            raw=path.read_bytes();pins[path.relative_to(args.game_root).as_posix()]=hashlib.sha256(raw).hexdigest();texts.append(('data/ini/'+filename.lower(),raw.decode('cp1252')))
    buttons={};sets={}
    for key,text in texts:
        target,kind=(buttons,'CommandButton') if key.endswith('commandbutton.ini') else (sets,'CommandSet')
        target.update(definition_blocks(text,kind))
    def field(body,key):
        values=field_values(body,key)
        return values[-1] if values else ''
    def command_sets(producer,seen=()):
        if producer not in objects or producer in seen:raise ValueError('Missing/cyclic producer: '+producer)
        parent,body=objects[producer]
        # Existence audit only: upgraded menus are witnesses too, not proof the
        # upgrade/production requirements are currently met by a player.
        direct=field_values(body,'CommandSet')
        return sorted(set(direct or (command_sets(parent,(*seen,producer)) if parent else [])))
    def purchase_targets(producer):
        menus=command_sets(producer)
        targets=[]
        for name in menus:
            if name not in sets:raise ValueError('Missing producer command set: '+name)
            for button_name in re.findall(r'^\s*\d+\s*=\s*(\w+)',sets[name],re.M):
                if button_name not in buttons:raise ValueError('Missing command button: '+button_name)
                button=buttons[button_name]
                if field(button,'Command').upper()=='UNIT_BUILD':targets.append(field(button,'Object'))
        return {'producer':producer,'commandSets':menus,'buildTargets':sorted(set(targets))}
    def purchase_root(unit):
        label=unit['sourceBuildFacts']['engineLabel']
        for path in unit['sourceBuildFacts']['paths']:
            if label in purchase_targets(path['producer'])['buildTargets']:return True
        return False
    source=json.loads(args.source.read_text(encoding='utf-8'));checked={};army={}
    suffixes=('VehicleDozer','InfantryWorker','VehicleChinook','VehicleSupplyTruck','InfantryHacker')
    nonpurchase={}
    for unit in source['unitBuildRules']:
        facts=unit['sourceBuildFacts'];label=facts.get('engineLabel','')
        if facts['status']!='verified' or unit.get('general') not in ('Air Force','Laser','Superweapon','Tank','Infantry','Nuke','Toxin','Demolition','Stealth') or not label.endswith(suffixes):continue
        flags=kinds(label);excluded=sorted(flags&{'DOZER','HARVESTER','MONEY_HACKER'})
        if not excluded:raise ValueError('Economy/builder unit not excluded by native flags: '+label)
        checked[label]=excluded
    expected={prefix+suffix for prefix in ('AirF_','Lazr_','SupW_') for suffix in ('AmericaVehicleDozer','AmericaVehicleChinook')}
    expected|={prefix+suffix for prefix in ('Tank_','Infa_','Nuke_') for suffix in ('ChinaVehicleDozer','ChinaVehicleSupplyTruck','ChinaInfantryHacker')}
    expected|={prefix+'GLAInfantryWorker' for prefix in ('Chem_','Demo_','Slth_')}
    if set(checked)!=expected:raise ValueError('Incomplete economy-unit source coverage: '+repr(sorted(expected-set(checked))))
    for label,flag in [('AirF_AmericaInfantryMissileDefender','INFANTRY'),('Tank_ChinaTankBattleMaster','VEHICLE'),('AirF_AmericaVehicleComanche','AIRCRAFT'),('Tank_ChinaVehicleHelix','AIRCRAFT')]:
        flags=kinds(label)
        if flag not in flags or flags&{'STRUCTURE','DOZER','HARVESTER','MONEY_HACKER'}:raise ValueError('Unexpected combat-unit category: '+label)
    for unit in source['unitBuildRules']:
        facts=unit['sourceBuildFacts'];label=facts.get('engineLabel','')
        if facts['status']!='verified' or unit.get('general') not in ('Air Force','Laser','Superweapon','Tank','Infantry','Nuke','Toxin','Demolition','Stealth'):continue
        if not purchase_root(unit):
            nonpurchase[label]=[purchase_targets(path['producer']) for path in facts['paths']]
            continue
        flags=kinds(label)
        if flags&{'STRUCTURE','DOZER','HARVESTER','MONEY_HACKER'}:continue
        category=next((key for key in ('AIRCRAFT','INFANTRY','VEHICLE') if key in flags),None)
        if category is None:raise ValueError('Verified army purchase lacks a native category: '+label)
        army[label]=category
    print(json.dumps({'kind':'unit_support_source_categories','excludedPurchases':checked,
        'armyPurchaseCount':len(army),'armyCategoryCounts':{key:list(army.values()).count(key) for key in ('INFANTRY','VEHICLE','AIRCRAFT')},
        'labelsWithoutDirectPurchaseWitness':nonpurchase,'inputHashes':pins},indent=2))


if __name__=='__main__':main()
