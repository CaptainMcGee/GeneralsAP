"""Bounded audio-free console checks; no game runtime is linked or launched."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from archipelago_build_foundry import REPO, read
from archipelago_private_msvc import verify, process_environment
from archipelago_integration_snapshot import sha
from archipelago_tank_slice_checks import check, WORKER
from test_native_boss_admission import function


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--toolchain', type=Path, required=True)
    parser.add_argument('--caller-only', action='store_true')
    parser.add_argument('--queue-only', action='store_true')
    parser.add_argument('--update-only', action='store_true')
    parser.add_argument('--wallet-only', action='store_true')
    parser.add_argument('--supply-only', action='store_true')
    parser.add_argument('--money-inbound', type=Path)
    parser.add_argument('--individual-inbound', type=Path)
    parser.add_argument('--work-inbound', type=Path)
    parser.add_argument('--support-inbound', type=Path)
    parser.add_argument('--trap-inbound', type=Path)
    parser.add_argument('--pool-inbound', type=Path)
    parser.add_argument('--slot-only', action='store_true')
    parser.add_argument('--opening-only', action='store_true')
    args = parser.parse_args()
    if sum((args.caller_only, args.queue_only, args.update_only, args.wallet_only, args.supply_only, args.slot_only)) > 1:
        raise ValueError('Select at most one focused check')
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to((REPO/'build/archipelago').resolve()):
        raise ValueError('Use a fresh integration output directory')
    private = verify(args.toolchain.resolve())
    prior = read(REPO/'build/archipelago/ap-promotions-parser-20261026-a/plan.json')
    installed = Path(prior['compiler']['path'])
    compiler = args.toolchain.resolve()/'bin/cl.exe'
    if Path(private['sourceDirectory']) != installed.parent or sha(compiler) != prior['compiler']['sha256']:
        raise ValueError('Compiler identity changed')
    process_environment()
    sdk = WORKER.parents[1]/'build/toolchains/windows-sdk-10.0.22621.1'
    for path, digest in prior['pins'].items():
        if '/toolchains/' in path.replace('\\', '/') and sha(Path(path)) != digest:
            raise ValueError('Pinned SDK changed: ' + path)
    vc = installed.parents[3]
    inc = sdk/'microsoft.windows.sdk.cpp/c/Include/10.0.22621.0'
    lib = sdk/'microsoft.windows.sdk.cpp.x86/c'
    os.environ['INCLUDE'] = ';'.join(map(str, (vc/'include', vc/'atlmfc/include', inc/'ucrt', inc/'shared', inc/'um')))
    os.environ['LIB'] = ';'.join(map(str, (vc/'lib/x86', lib/'ucrt/x86', lib/'um/x86')))
    os.environ['PATH'] = str(compiler.parent) + os.pathsep + os.environ['PATH']
    if os.environ.get('CL') or os.environ.get('_CL_'):
        raise ValueError('Injected compiler flags are not allowed')
    out.mkdir(parents=True)
    common = [compiler, '/nologo', '/std:c++20', '/EHsc', '/MD', '/D_CRT_SECURE_NO_WARNINGS',
              '/I'+str(REPO/'GeneralsMD/Code/GameEngine/Include')]
    if args.supply_only:
        source_root = REPO/'GeneralsMD/Code/GameEngine/Source'
        for name, relative, methods in (
            ('save', 'Common/RTS/Player.cpp', (
                ('WALLET_XFER', 'void Player::xferAPRewardWallet('),
                ('SUPPLY_XFER', 'void Player::xferAPSupplyEconomy('))),
            ('stock', 'GameLogic/Object/Update/DockUpdate/SupplyWarehouseDockUpdate.cpp', (
                ('ADD_BOXES', 'Bool SupplyWarehouseDockUpdate::addAPReserveBoxes('),
                ('SET_CASH', 'void SupplyWarehouseDockUpdate::setCashValue('),
                ('STOCK_XFER', 'void SupplyWarehouseDockUpdate::xfer('))),
        ):
            source_text = (source_root/relative).read_text()
            fixture = (REPO/f'scripts/tests/native_supply_{name}.cpp.in').read_text()
            for marker, signature in methods:
                fixture = fixture.replace('/* '+marker+' */', function(source_text, signature))
            cpp = out/f'{name}.cpp'
            cpp.write_text(fixture, encoding='utf-8')
            check([*common, cpp, '/Fe'+str(out/f'{name}.exe'), '/Fo'+str(out/f'{name}.obj')], out/f'{name}-compile', 60)
            check([out/f'{name}.exe'], out/f'{name}-test', 15)
        print('Native player wallet, supply receipt state and dock stock checks passed.')
        return
    source = REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/ProductionUpdate.cpp'
    refund = (REPO/'scripts/tests/native_reward_refund.cpp.in').read_text()
    refund = refund.replace('/* CANCEL */', function(source.read_text(), 'void ProductionUpdate::cancelUnitCreate('))
    (out/'refund.cpp').write_text(refund, encoding='utf-8')
    if args.opening_only:
        state=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
        actions=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ScriptEngine/ScriptActions.cpp'
        player=REPO/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Player.cpp'
        types=(REPO/'scripts/tests/native_reward_wallet_save.cpp.in').read_text().split('int main(')[0]
        types=types.replace('/* WALLET_XFER */',function(player.read_text(),'void Player::xferAPRewardWallet(')).replace('int run()','int checkWallet()')
        types=types.replace('std::string value;', 'std::string value; static const AsciiString TheEmptyString; bool isEmpty() const {return value.empty();}',1)
        types=types.replace('TestMoney money;', 'TestMoney money; GameDifficulty difficulty=DIFFICULTY_NORMAL; GameDifficulty getPlayerDifficulty(){return difficulty;}',1)
        fixture=(REPO/'scripts/tests/native_money_opening.cpp.in').read_text().replace('/* WALLET_TYPES */',types)
        context=(REPO/'scripts/tests/native_script_opening_context.cpp.in').read_text().split('/* CONTEXT_CHECKS */')
        if len(context)!=2:
            raise ValueError('Opening script-context fixture markers changed')
        fixture=fixture.replace('/* SCRIPT_CONTEXT */',context[0]).replace('/* SCRIPT_CONTEXT_CHECKS */',context[1])
        engine=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ScriptEngine/ScriptEngine.cpp'
        fixture=fixture.replace('/* EXECUTE_SCRIPT */',function(engine.read_text(),'void ScriptEngine::executeScript('))
        fixture=fixture.replace('/* FRIEND_EXECUTE */',function(engine.read_text(),'void ScriptEngine::friend_executeAction('))
        for marker,path,name in (('ARM',state,'void ArchipelagoState::armMissionStartOptions('),
            ('ADJUST',state,'UnsignedInt ArchipelagoState::adjustMissionStartMoneyForPlayer('),
            ('RECONCILE',state,'void ArchipelagoState::reconcileStartingMoney('),
            ('SET',actions,'void ScriptActions::doSetMoney('),('GIVE',actions,'void ScriptActions::doGiveMoney(')):
            fixture=fixture.replace('/* '+marker+' */',function(path.read_text(),name))
        (out/'opening.cpp').write_text(fixture,encoding='utf-8')
        check([*common,out/'opening.cpp','/Fe'+str(out/'opening.exe'),'/Fo'+str(out/'opening.obj')],out/'opening-compile',60)
        check([out/'opening.exe'],out/'opening-test',30)
        flags=[s for s in prior['command'][1:] if not s.lower().startswith(('/fo','/fd')) and not s.lower().endswith('.cpp')]
        for caller in (state,actions,engine):
            check([compiler,*flags,caller,'/Fo'+str(out/(caller.stem+'.obj')),'/Fd'+str(out/(caller.stem+'.pdb'))],out/(caller.stem+'-compile'),90)
        print('Actual script dispatch, opening paths and all three native callers passed; no gameplay proof.');return
    if args.slot_only: source=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoSlotData.cpp'
    if args.pool_inbound:
        fixture=REPO/'scripts/tests/native_pool_delivery.cpp.in'
        actual=(REPO/'scripts/tests/native_individual_receipts.cpp.in').read_text().split('int run(')[0]
        state=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
        actual=actual.replace('/* IS_UNLOCKED */',function(state.read_text(),'Bool ArchipelagoState::isUnitUnlocked('))
        actual=actual.replace('/* PURCHASE */',function(state.read_text(),'Bool ArchipelagoState::isIndividualUnitPurchaseBlocked('))
        (out/'pool.cpp').write_text(fixture.read_text().replace('/* ACTUAL_UNIT_TYPES */',actual),encoding='utf-8')
        check([*common,out/'pool.cpp','/Fe'+str(out/'pool.exe'),'/Fo'+str(out/'pool.obj')],out/'pool-compile',60)
        check([out/'pool.exe',args.pool_inbound.resolve().with_name('pool-slot.json'),args.pool_inbound.resolve()],out/'pool-test',30)
        print('Actual exported pool accepted by native shared slot and receipt parser; no gameplay proof.');return
    if args.trap_inbound:
        from archipelago_check_tank_progress import connected_source
        saved,_=connected_source()
        (out/'traps.cpp').write_text(saved,encoding='utf-8')
        check([*common,out/'traps.cpp','/Fe'+str(out/'traps.exe'),'/Fo'+str(out/'traps.obj')],out/'traps-compile',60)
        check([out/'traps.exe','--trap-save',args.trap_inbound.resolve(),out/'trap-data'],out/'traps-test',60)
        flags=[s for s in prior['command'][1:] if not s.lower().startswith(('/fo','/fd')) and not s.lower().endswith('.cpp')]
        for relative in ('GameLogic/ArchipelagoState.cpp','GameLogic/ArchipelagoSlotData.cpp','Common/RTS/Player.cpp',
                         'GameLogic/Object/Update/ProductionUpdate.cpp','GameLogic/Object/Update/AIUpdate/DozerAIUpdate.cpp'):
            caller=REPO/'GeneralsMD/Code/GameEngine/Source'/relative
            check([compiler,*flags,caller,'/Fo'+str(out/(caller.stem+'.obj')),'/Fd'+str(out/(caller.stem+'.pdb'))],out/(caller.stem+'-compile'),90)
        print('Actual sequential trap persistence/timing/effect paths and native callers passed; no gameplay proof.');return
    if args.support_inbound:
        from archipelago_check_tank_progress import connected_source
        saved,_=connected_source()
        (out/'support.cpp').write_text(saved,encoding='utf-8')
        check([*common,out/'support.cpp','/Fe'+str(out/'support.exe'),'/Fo'+str(out/'support.obj')],out/'support-compile',60)
        check([out/'support.exe','--support-save',args.support_inbound.resolve(),out/'support-data'],out/'support-test',30)
        ability=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/SpecialAbilityUpdate.cpp'
        original=REPO/'build/archipelago/ap-permanent-rewards-20261030-a/support-20261030-a/before/GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/SpecialAbilityUpdate.cpp'
        text=ability.read_text();old=original.read_text()
        capture=(REPO/'scripts/tests/native_capture_training.cpp.in').read_text()
        for marker,name in (('START','void SpecialAbilityUpdate::startPreparation('),('CONTINUE','Bool SpecialAbilityUpdate::continuePreparation('),
                            ('END','void SpecialAbilityUpdate::endPreparation('),('XFER','void SpecialAbilityUpdate::xfer(')):
            capture=capture.replace('/* '+marker+' */',function(text,name))
        capture=capture.replace('/* LEGACY_XFER */',function(old,'void SpecialAbilityUpdate::xfer(').replace('SpecialAbilityUpdate::xfer(','SpecialAbilityUpdate::xferLegacy(',1))
        owner=function(text,'  if(m_apCapturePreparationFrames &&')
        capture=capture.replace('/* OWNER_CHECK */',owner)
        currentUpdate=function(text,'UpdateSleepTime SpecialAbilityUpdate::update(')
        oldUpdate=function(old,'UpdateSleepTime SpecialAbilityUpdate::update(')
        if currentUpdate.replace(owner,'').split()!=oldUpdate.split():raise ValueError('Capture update changed beyond bounded ownership guard')
        if function(text,'void SpecialAbilityUpdate::triggerAbilityEffect(').split()!=function(old,'void SpecialAbilityUpdate::triggerAbilityEffect(').split():
            raise ValueError('Capture reward changed native capture/combat effect dispatch')
        thing=REPO/'GeneralsMD/Code/GameEngine/Source/Common/Thing/ThingTemplate.cpp'
        oldThing=original.parents[3]/'Common/Thing/ThingTemplate.cpp'
        if function(thing.read_text(),'Int ThingTemplate::calcCostToBuild(').split()!=function(oldThing.read_text(),'Int ThingTemplate::calcCostToBuild(').split():
            raise ValueError('Discount reward changed native valuation instead of only the purchase quote')
        (out/'capture.cpp').write_text(capture,encoding='utf-8')
        check([*common,out/'capture.cpp','/Fe'+str(out/'capture.exe'),'/Fo'+str(out/'capture.obj')],out/'capture-compile',60)
        check([out/'capture.exe'],out/'capture-test',30)
        flags=[s for s in prior['command'][1:] if not s.lower().startswith(('/fo','/fd')) and not s.lower().endswith('.cpp')]
        for relative in ('GameLogic/ArchipelagoState.cpp','GameLogic/ArchipelagoSlotData.cpp','Common/Thing/ThingTemplate.cpp',
                         'GameLogic/Object/Update/SpecialAbilityUpdate.cpp','GameLogic/Object/Update/ProductionUpdate.cpp',
                         'Common/RTS/Player.cpp','Common/System/BuildAssistant.cpp','GameClient/GUI/GUICallbacks/ControlBarPopupDescription.cpp'):
            caller=REPO/'GeneralsMD/Code/GameEngine/Source'/relative
            check([compiler,*flags,caller,'/Fo'+str(out/(caller.stem+'.obj')),'/Fd'+str(out/(caller.stem+'.pdb'))],out/(caller.stem+'-compile'),90)
        print('Actual discount/capture receipt, pricing, preparation and snapshot paths passed; no gameplay proof.');return
    if args.work_inbound:
        from archipelago_check_tank_progress import connected_source
        saved,_=connected_source()
        (out/'work.cpp').write_text(saved,encoding='utf-8')
        check([*common,out/'work.cpp','/Fe'+str(out/'work.exe'),'/Fo'+str(out/'work.obj')],out/'work-compile',60)
        check([out/'work.exe','--work-save',args.work_inbound.resolve(),out/'work-data'],out/'work-test',30)
        times=(REPO/'scripts/tests/native_work_times.cpp.in').read_text()
        for marker,relative,name in (
            ('THING_TIME','Common/Thing/ThingTemplate.cpp','Int ThingTemplate::calcTimeToBuild('),
            ('UPGRADE_TIME','Common/System/Upgrade.cpp','Int UpgradeTemplate::calcTimeToBuild(')):
            times=times.replace('/* '+marker+' */',function((REPO/'GeneralsMD/Code/GameEngine/Source'/relative).read_text(),name))
        (out/'times.cpp').write_text(times,encoding='utf-8')
        check([*common,out/'times.cpp','/Fe'+str(out/'times.exe'),'/Fo'+str(out/'times.obj')],out/'times-compile',60)
        check([out/'times.exe'],out/'times-test',30)
        flags=[s for s in prior['command'][1:] if not s.lower().startswith(('/fo','/fd')) and not s.lower().endswith('.cpp')]
        for relative in ('GameLogic/ArchipelagoState.cpp','GameLogic/ArchipelagoSlotData.cpp',
                         'GameLogic/Object/Update/AIUpdate/DozerAIUpdate.cpp','GameLogic/Object/Update/AIUpdate/WorkerAIUpdate.cpp',
                         'Common/Thing/ThingTemplate.cpp','Common/System/Upgrade.cpp'):
            caller=REPO/'GeneralsMD/Code/GameEngine/Source'/relative
            check([compiler,*flags,caller,'/Fo'+str(out/(caller.stem+'.obj')),'/Fd'+str(out/(caller.stem+'.pdb'))],out/(caller.stem+'-compile'),90)
        print('Actual bounded production/repair and saved paths passed; no gameplay proof.');return
    if args.individual_inbound:
        state=REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
        fixture=(REPO/'scripts/tests/native_individual_receipts.cpp.in').read_text()
        fixture=fixture.replace('/* IS_UNLOCKED */',function(state.read_text(),'Bool ArchipelagoState::isUnitUnlocked('))
        fixture=fixture.replace('/* PURCHASE */',function(state.read_text(),'Bool ArchipelagoState::isIndividualUnitPurchaseBlocked('))
        (out/'individual.cpp').write_text(fixture,encoding='utf-8')
        check([*common,out/'individual.cpp','/Fe'+str(out/'individual.exe'),'/Fo'+str(out/'individual.obj')],out/'individual-compile',60)
        check([out/'individual.exe',args.individual_inbound.resolve(),out/'progress.json',args.individual_inbound.resolve().with_name('individual-slot.json')],out/'individual-test',30)
        from archipelago_check_tank_progress import connected_source
        saved,_=connected_source()
        (out/'actual-save.cpp').write_text(saved,encoding='utf-8')
        check([*common,out/'actual-save.cpp','/Fe'+str(out/'actual-save.exe'),'/Fo'+str(out/'actual-save.obj')],out/'actual-save-compile',60)
        check([out/'actual-save.exe','--unit-save',args.individual_inbound.resolve(),out/'actual-save-data'],out/'actual-save-test',30)
        flags=[s for s in prior['command'][1:] if not s.lower().startswith(('/fo','/fd')) and not s.lower().endswith('.cpp')]
        for caller in (state,REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoSlotData.cpp',
                       REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/ProductionUpdate.cpp'):
            check([compiler,*flags,caller,'/Fo'+str(out/(caller.stem+'.obj')),'/Fd'+str(out/(caller.stem+'.pdb'))],out/(caller.stem+'-compile'),90)
        print('Actual unit receipt/save/permission paths and native callers passed; no gameplay proof.');return
    if args.money_inbound:
        playerSource=REPO/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Player.cpp'
        types=(REPO/'scripts/tests/native_reward_wallet_save.cpp.in').read_text().split('int main(')[0]
        types=types.replace('/* WALLET_XFER */',function(playerSource.read_text(),'void Player::xferAPRewardWallet('))
        types=types.replace('int run()','int checkWallet()')
        fixture=(REPO/'scripts/tests/native_money_receipts.cpp.in').read_text().replace('/* WALLET_TYPES */',types)
        (out/'money.cpp').write_text(fixture,encoding='utf-8')
        check([*common,out/'money.cpp','/Fe'+str(out/'money.exe'),'/Fo'+str(out/'money.obj')],out/'money-compile',60)
        check([out/'money.exe',args.money_inbound.resolve(),out/'progress.json'],out/'money-test',30)
        print('Actual money receipt and progress/wallet persistence checks passed.');return
    if args.wallet_only:
        source = REPO/'GeneralsMD/Code/GameEngine/Source/Common/RTS/Player.cpp'
        fixture = (REPO/'scripts/tests/native_reward_wallet_save.cpp.in').read_text()
        fixture = fixture.replace('/* WALLET_XFER */', function(source.read_text(), 'void Player::xferAPRewardWallet('))
        (out/'wallet.cpp').write_text(fixture, encoding='utf-8')
        check([*common, out/'wallet.cpp', '/Fe'+str(out/'wallet.exe'), '/Fo'+str(out/'wallet.obj')], out/'wallet-compile', 60)
        check([out/'wallet.exe'], out/'wallet-test', 15)
    if args.update_only:
        source = REPO/'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp'
        fixture = (REPO/'scripts/tests/native_reward_startup.cpp.in').read_text()
        fixture = fixture.replace('/* UPDATE */', function(source.read_text(), 'void ArchipelagoState::update('))
        (out/'startup.cpp').write_text(fixture, encoding='utf-8')
        check([*common, out/'startup.cpp', '/Fe'+str(out/'startup.exe'), '/Fo'+str(out/'startup.obj')], out/'startup-compile', 60)
        check([out/'startup.exe'], out/'startup-test', 15)
    if args.queue_only:
        old = REPO/'build/archipelago/ap-permanent-rewards-20261030-a/before/GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/ProductionUpdate.cpp'
        fixture = (REPO/'scripts/tests/native_reward_queue_save.cpp.in').read_text()
        fixture = fixture.replace('/* CURRENT_XFER */', function(source.read_text(), 'void ProductionUpdate::xfer('))
        fixture = fixture.replace('/* LEGACY_XFER */', function(old.read_text(), 'void ProductionUpdate::xfer(').replace('ProductionUpdate::xfer(', 'ProductionUpdate::xferLegacy(', 1))
        (out/'queue.cpp').write_text(fixture, encoding='utf-8')
        check([*common, out/'queue.cpp', '/Fe'+str(out/'queue.exe'), '/Fo'+str(out/'queue.obj')], out/'queue-compile', 60)
        check([out/'queue.exe'], out/'queue-test', 15)
        print('Actual production queue writer/reader checks passed, including the saved legacy function.')
        return
    for name, fixture in (('funds', REPO/'scripts/tests/native_reward_funds.cpp'), ('refund', out/'refund.cpp')):
        if args.caller_only or args.update_only or args.wallet_only or args.slot_only:
            continue
        check([*common, fixture, '/Fe'+str(out/(name+'.exe')), '/Fo'+str(out/(name+'.obj'))], out/(name+'-compile'), 60)
        check([out/(name+'.exe')], out/(name+'-test'), 15)
    # Compile the real changed caller against current engine headers, without
    # linking any engine executable or running a post-build hook.
    command = prior['command'][1:]
    flags = [s for s in command if not s.lower().startswith(('/fo', '/fd'))
             and not s.lower().endswith('.cpp')]
    check([compiler, *flags, source, '/Fo'+str(out/(source.stem+'.obj')),
           '/Fd'+str(out/(source.stem+'.pdb'))], out/'source-caller', 90)
    pins = [source, REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic/Module/ProductionUpdate.h',
            REPO/'GeneralsMD/Code/GameEngine/Include/Common/Player.h',
            REPO/'GeneralsMD/Code/GameEngine/Include/GameLogic/APRewardFunds.h', Path(__file__),
            REPO/'scripts/tests/native_reward_wallet_save.cpp.in',
            REPO/'scripts/tests/native_reward_funds.cpp', REPO/'scripts/tests/native_reward_refund.cpp.in']
    (out/'verification.json').write_text(json.dumps({'gameLaunched': False,
        'checks': (['actual-wallet', 'player-caller'] if args.wallet_only else
                  ['actual-startup', 'state-caller'] if args.update_only else
                  ['production-caller'] if args.caller_only else ['funds', 'actual-refund', 'production-caller']),
        'sourceHashes': {str(p): sha(p) for p in pins}}, indent=2), encoding='utf-8')
    print('Selected native checks passed. No game linked or launched.')


if __name__ == '__main__':main()
