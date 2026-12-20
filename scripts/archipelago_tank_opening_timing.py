"""Extract Tank startup timing from an existing map/native source; no execution."""
import argparse,hashlib,json,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P/'scripts'))
from archipelago_tank_mission import map_reader
from archipelago_inspect_tank_scripts import sides_and_scripts

def inspect_timing(map_path):
    engine=P/'GeneralsMD/Code/GameEngine/Source/Common/GameEngine.cpp'
    script_engine=P/'GeneralsMD/Code/GameEngine/Source/GameLogic/ScriptEngine/ScriptEngine.cpp'
    startup=engine.read_text(encoding='utf-8',errors='strict')
    timers=script_engine.read_text(encoding='utf-8',errors='strict')
    if 'setGameDifficulty( DIFFICULTY_NORMAL )' not in startup or 'ConvertDurationFromMsecsToFrames(value*1000)' not in timers:
        raise ValueError('Native launch difficulty or timer units changed; re-review semantics')
    reader=map_reader(P.parent.parent/'46e5/GeneralsAP')
    sides,lists,raw=sides_and_scripts(reader,map_path.read_bytes())
    scripts=[{'side':side.get('playerName'),**row} for side,rows in zip(sides,lists) for row in rows]
    def unique(name):
        rows=[r for r in scripts if r['name']==name]
        if len(rows)!=1:raise ValueError('Missing/ambiguous script: '+name)
        return rows[0]
    end=unique('CINE1.3_Camera End')
    if not any(a['name']=='ENABLE_INPUT' for a in end['actions']):raise ValueError('Intro/input checkpoint changed')
    results=[]
    for difficulty,label,expected in [('easy','Easy',180),('normal','Norm',120),('hard','Hard',60)]:
        start=unique(f'TankGen_{label}_Can build Delay')
        finish=unique(f'TankGen_{label}_Can build teams/buildings')
        name=f'{label} Can-Build Delay'
        actions=[a for a in start['actions'] if a['name']=='SET_MILLISECOND_TIMER' and a['parameters'][0]['text']==name]
        enables=[a for a in end['actions'] if a['name']=='ENABLE_SCRIPT' and a['parameters'][0]['text']==start['name']]
        if (len(actions)!=1 or len(enables)!=1 or actions[0]['parameters'][1]['real']!=expected
            or not start[difficulty] or start['active'] or not start.get('groupActive',True)
            or start['subroutine'] or start['elseActions'] or not start['oneShot']
            or start['conditionsAny'] != [[{'name':'CONDITION_TRUE','numericType':3,'parameters':[]}]]
            or [start[k] for k in ('easy','normal','hard')] != [k==difficulty for k in ('easy','normal','hard')]):
            raise ValueError('Startup dependency changed: '+label)
        if not {'PLAYER_ENABLE_BASE_CONSTRUCTION','PLAYER_ENABLE_UNIT_CONSTRUCTION'}.issubset({a['name'] for a in finish['actions']}):
            raise ValueError('Construction enable actions changed')
        if not any(c['name']=='TIMER_EXPIRED' and c['parameters'][0]['text']==name for branch in finish['conditionsAny'] for c in branch):
            raise ValueError('Construction gate timer changed')
        results.append({'gameDifficulty':difficulty,'delayAfterIntroEndsSeconds':expected,
            'delayScript':start,'enableScript':finish,
            'earliestNewBuildPlanningCheckpointSecondsAfterIntro':expected})
    routes=[r for r in scripts if r['side']=='AIOpponent' and r['group']=='TankGen_Atk Scripts']
    return {'schemaVersion':1,'kind':'generalsap_tank_source_opening_timing',
        'inputs':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in (map_path,engine,script_engine)},
        'scriptChunkSha256':hashlib.sha256(raw).hexdigest(),'launchGameDifficulty':'normal',
        'timerUnit':'seconds; native setTimer converts the real value*1000 to frames',
        'introEnableScript':end,'constructionDelays':results,'attackRouteScripts':routes,
        'confirmedFirstAttackArrivalSeconds':None,
        'conservativePlanning':{
            'newBuildCheckpointSecondsAfterIntro':120,'addedProductionOrTravelMarginSeconds':0,
            'scope':'Early checkpoint for the normal newly built wave only, not a verified first-arrival time or guaranteed safe window.',
            'earlierThreatsRuledOut':False,
            'unresolved':['Preplaced force reactions and any recruitment before new construction',
                          'Team build conditions/assembly and follow-up dispatch',
                          'Waypoint traversal, unit movement and pathfinding to the base',
                          'Income/production feasible before and through pressure'],
            'fallback':'Credit no extra buildup time from unproved queue/travel assumptions; earlier threats keep the whole-opening timing unqualified.'},
        'playerObservation':'First force arrived a few minutes after about20Rangers were ready; approximate relative timing, no absolute timestamp.',
        'gameExecuted':False,'openingQualified':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--map',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();result=inspect_timing(a.map.resolve())
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('Source-derived construction delays: Easy180/Normal120/Hard60 seconds after intro. First-arrival timing remains unqualified; zero added queue/travel margin for conservative planning. No game executed.')
if __name__=='__main__':main()
