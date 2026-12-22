"""Read existing Tank map script bytes; never changes a map or starts a game."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import archipelago_inspect_tank_scripts as t
import json
import hashlib
reader=t.map_reader(t.DONOR)
sides,lists,_=t.sides_and_scripts(reader,t.MAP.read_bytes())
rows=[]
for side,scripts in zip(sides,lists):
    for s in scripts:
        money=[e for e in s['actions']+s['elseActions'] if 'MONEY' in str(e['name'])]
        if money:rows.append({'side':side.get('playerName'),'name':s['name'],'group':s['group'],
                              'conditions':s['conditionsAny'],'money':money,
                              'flags':{k:v for k,v in s.items() if isinstance(v,(bool,int))}})
print(json.dumps({'map':str(t.MAP),'mapSha256':hashlib.sha256(t.MAP.read_bytes()).hexdigest(),
                  'moneyScripts':rows},indent=2))
