"""Compile connected production progress methods, using the qualified tool path."""
import argparse
from pathlib import Path
import sys
from archipelago_build_foundry import REPO, read
from archipelago_integration_snapshot import sha
from archipelago_private_msvc import verify, process_environment
from archipelago_tank_slice_checks import check, WORKER
from archipelago_verify_offline_path import write_new


def connected_source():
    sys.path.insert(0,str(REPO/'scripts/tests'))
    from test_native_boss_admission import function
    state_path=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
    object_path=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Object.cpp'
    spawner_path=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner.cpp'
    template_path=REPO/'scripts/tests/native_tank_progress.cpp.in'
    source=state_path.read_text();obj=object_path.read_text();spawner=spawner_path.read_text()
    helpers='\n'.join(function(source,s) for s in ('static void escapeJsonString(', 'static void writeStringArray(',
        'static void writeIntArray(','static void writeRawJsonArray(','static void writeFutureLocationStateArrays('))
    methods='\n'.join(function(source,s) for s in ('Bool ArchipelagoState::grantCheckForKill(',
        'Bool ArchipelagoState::markRuntimeCheckComplete(','Bool ArchipelagoState::saveToFile(',
        'void ArchipelagoState::loadFromFile(','void ArchipelagoState::exportBridgeState('))
    dispatch=function(obj,'void Object::scoreTheKill(').split('// if the other player is not a playable side')[0]+'\n}'
    cpp=template_path.read_text().replace('/* JSON_HELPERS */',helpers).replace('/* METHODS */',methods)
    cpp=cpp.replace('/* ROOT_DISPATCH */',dispatch).replace('/* ROOT_REWARD */',function(spawner,'void UnlockableCheckSpawner::onArchipelagoCheckKilled('))
    cpp=cpp.replace('/* WORK_METHODS */','\n'.join(function(source,s) for s in (
        'Bool ArchipelagoState::workRewardsReady(', 'Real ArchipelagoState::getProductionMultiplier(',
        'Real ArchipelagoState::getBuildingRepairMultiplier(')))
    dozer=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/AIUpdate/DozerAIUpdate.cpp'
    repair=dozer.read_text().split('// figure out how much health we will restore this frame',1)[1].split('// try to give it a little bit-o-health',1)[0]
    repair='Real repairedHealth(Object* dozer,Object* goalObject,Real rate,Real maximum){\n' \
        'struct Body{Real maximum;Real getMaxHealth(){return maximum;}} storage{maximum};auto* body=&storage;\n' \
        'struct Dozer{Real rate;Real getRepairHealthPerSecond(){return rate;}} service{rate};auto* dozerAI=&service;\n' \
        +repair+'\nreturn health;\n}'
    cpp=cpp.replace('/* REPAIR_HEALTH */',repair)
    cpp=cpp.replace('/* SUPPORT_METHODS */','\n'.join(function(source,s) for s in (
        'Bool ArchipelagoState::supportRewardsReady(', 'Int ArchipelagoState::getUnitDiscountPercent(',
        'UnsignedInt ArchipelagoState::getCapturePreparationFrames(')))
    cpp=cpp.replace('/* TRAP_METHODS */','\n'.join(function(source,s) for s in (
        'Bool ArchipelagoState::trapsReady(', 'Bool ArchipelagoState::isRadarInterferenceActive(',
        'Bool ArchipelagoState::shouldAdvanceProduction(', 'void ArchipelagoState::updateSequentialTraps(')))
    thing=REPO/'GeneralsMD/Code/GameEngine/Source/Common/Thing/ThingTemplate.cpp'
    cpp=cpp.replace('/* UNIT_COST */','\n'.join(function(thing.read_text(),name) for name in (
        'Int ThingTemplate::calcCostToBuild(', 'Int ThingTemplate::calcPurchaseCostToBuild(')))
    player=REPO/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Player.cpp'
    cpp=cpp.replace('/* CAN_AFFORD */',function(player.read_text(),'Bool Player::canAffordBuild('))
    cpp=cpp.replace('/* HAS_RADAR */',function(player.read_text(),'Bool Player::hasRadar('))
    production=(REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/ProductionUpdate.cpp').read_text()
    step=production.split('// increase the frames we\'ve been under production for',1)[1].split('// how many total logic frames',1)[0]
    cpp=cpp.replace('/* PRODUCTION_STEP */','void productionStep(Player* player,int& count){\n'
        'struct Entry{int& m_framesUnderConstruction;};Entry entry{count};auto* production=&entry;\n'+step+'\n}')
    building=dozer.read_text().split('Int framesToBuild = goalObject->getTemplate()->calcTimeToBuild',1)[1]
    building='Int framesToBuild = goalObject->getTemplate()->calcTimeToBuild'+building.split('//\n\t\t\t\t// since we\'ve just actually contributed',1)[0]
    cpp=cpp.replace('/* CONSTRUCTION_STEP */','void constructionStep(Object* dozer,Object* goalObject){\n'+building+'\n}')
    return cpp,(state_path,object_path,spawner_path,template_path,dozer,thing,player)


def run(out, native, slot, tools):
    from archipelago_tank_slice_build import require_qualification
    require_qualification(native);verify(tools);process_environment()
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('New integration output required')
    out.mkdir(parents=True,exist_ok=False)
    cpp,pins=connected_source()
    path=out/'fixture.cpp';path.write_text(cpp,encoding='utf-8')
    import os
    original=Path(read(tools/'manifest.json')['sourceDirectory']);vc=original.parents[2]
    sdk=WORKER.parents[1]/'build/toolchains/windows-sdk-10.0.22621.1'
    inc=sdk/'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0';lib=sdk/'microsoft.windows.sdk.cpp.x86/c'
    os.environ['INCLUDE']=';'.join(map(str,[vc/'include',inc/'ucrt',inc/'shared',inc/'um']))
    os.environ['LIB']=';'.join(map(str,[vc/'lib/x86',lib/'ucrt/x86',lib/'um/x86']))
    os.environ['PATH']=str(tools/'bin')+os.pathsep+os.environ['PATH']
    old=read(native/'compile-plan.json')['command']
    command=[str(tools/'bin/cl.exe')]+[arg for arg in old[1:] if not arg.startswith(('/Fe','/Fo','/Fd')) and arg!=str(native/'fixture.cpp')]
    command += [str(path),'/Fe'+str(out/'fixture.exe'),'/Fo'+str(out/'fixture.obj'),'/Fd'+str(out/'fixture.pdb')]
    write_new(out/'compile-plan.json',{'command':command,'syntheticOnly':True,
        'sourceHashes':{str(p):sha(p) for p in (*pins,path,Path(__file__))}})
    check(command,out/'compile',60)
    check([out/'fixture.exe',slot,out/'data'],out/'tests',30)
    print('Connected actual root completion, atomic save, outbound and reload checks passed without the engine.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('out','native','slot','tools'):p.add_argument('--'+name,required=True,type=Path)
    args=p.parse_args();run(args.out.resolve(),args.native.resolve(),args.slot.resolve(),args.tools.resolve())
