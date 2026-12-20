"""Compose an unused private Tank economy case; no launch or live receipt writer."""
import argparse
from copy import deepcopy
from pathlib import Path

from archipelago_build_foundry import REPO, read, load_compiler
from archipelago_integration_snapshot import sha
from archipelago_prepare_placement_audit import prepare as prepare_geometry
from archipelago_prepare_tank_slice import prepare as propose, compile_proposal
from archipelago_prepare_tank_slice_check import prepare as prepare_case, opening_policy, ITEMS
from archipelago_tank_slice_build import new_output, package, verify_lock
from archipelago_tank_slice_checks import check
from archipelago_verify_offline_path import write_new


def current_component(original, profile):
    """Keep authored requirements and root identities, not historical stats."""
    c=load_compiler()
    if len(original['camps'])!=1 or original['camps'][0]['clusterId']!='rocket_tank_hold_medium' or original['counters']:
        raise ValueError('Expected the saved six-root Tank proposal component')
    camp=original['camps'][0]
    placements={'schemaVersion':1,'camps':{camp['clusterId']:{
        'mapKey':camp['mapKey'],'center':deepcopy(camp['center']),
        'defendRadius':camp['defendRadius'],'maxChaseRadius':camp['maxChaseRadius']}}}
    manifest={'schemaVersion':2,'kind':'combat_lab_experiment',
        'settings':{'purpose':'offline_economy_case_no_combat_evidence'},'fileHashes':{}}
    manifest['experimentId']=c.digest(manifest)
    evidence={'schemaVersion':2,'kind':'combat_lab_evidence','manifest':manifest,'recommendations':[]}
    bundle,report=c.compile_content(deepcopy(original['authoredSource']),evidence,placements,
        deepcopy(profile['profile']),deepcopy(original['identityRegistry']))
    if (report['errors'] or report['rootCount']!=6 or bundle['counters']
            or bundle['combatProfileHash']!=profile['combatProfileHash']
            or bundle['authoredSource']!=original['authoredSource']
            or bundle['camps'][0]['units']!=camp['units']
            or bundle['identityRegistry']!=original['identityRegistry']):
        raise ValueError('Economy preparation changed source requirements or root identities')
    return bundle


def content(component, inspection, retail, out):
    new_output(out)
    pins={str(p.resolve()):sha(p) for p in (component,inspection,
        REPO/'Data/Archipelago/contracts/foundry_combat_profile.json')}
    bundle=current_component(read(component),read(REPO/'Data/Archipelago/contracts/foundry_combat_profile.json'))
    write_new(out/'component.fixture.json',bundle)
    prepare_geometry(REPO,inspection,[retail/'INIZH.big',retail/'PatchINI.big'],out/'geometry.json')
    propose(out/'component.fixture.json',out/'geometry.json',retail,out/'proposal')
    check([Path('C:/Program Files/nodejs/node.exe'),REPO/'scripts/archipelago_survey_tank_slice.mjs',
        REPO/'tools/cluster-editor',out/'proposal'],out/'placement-worker',120)
    compile_proposal(out/'proposal',reward_policy=opening_policy().to_dict())
    verify_lock(pins)
    write_new(out/'content-receipt.json',{'schemaVersion':1,'sourceHashes':pins,
        'privateFixtureOnly':True,'productionSeedReady':False,'launchAuthorized':False,
        'authoredLogicChanged':False,'combatProfileHash':bundle['combatProfileHash']})


def staged_money_receipt(slot):
    from _foundry_offline.permanent_rewards import money_policy
    if slot.get('startingMoneyPolicy')!=money_policy(opening_policy()):
        raise ValueError('Wrong opening money policy')
    return {'schemaVersion':1,'kind':'generalsap_private_receipt_proposal',
        **{k:slot[k] for k in ('seedId','slotName','sessionNonce')},
        'startingMoneyPolicy':deepcopy(slot['startingMoneyPolicy']),
        'expectedReceiptPrefix':deepcopy(ITEMS),
        'appendReceipt':{'sequence':1,'kind':'grant_money','groupId':'starting_money','apItemId':270100006},
        'expectedCashIncrease':500,'applyAutomatically':False,'applied':False,
        'instructions':'Append only after the income baseline and a save. Preserve the live session and progress; never replace it with this file.'}


def assemble(proposal, candidate, retail, out, *, record_opening=False):
    new_output(out)
    receipt=read(candidate/'candidate.json')
    package(out/'package',candidate,Path(receipt['bridgeDirectory']),proposal,retail)
    prepare_case(out/'package',candidate,retail,out/'fresh-case',opening_check=True,record_opening=record_opening)
    slot=read(out/'fresh-case/runtime/Inputs/Seed-Slot-Data.fixture.json')
    write_new(out/'Staged/StartingMoney.receipt-proposal.json',staged_money_receipt(slot))
    plan=read(out/'fresh-case/player-case/launch-plan.json')
    write_new(out/'ready.json',{'schemaVersion':1,'caseId':plan['caseId'],
        'plan':str((out/'fresh-case/player-case/launch-plan.json').resolve()),
        'candidateSha256':receipt['sha256'],'initialCash':3000,
        'initialGrants':deepcopy(ITEMS),'laterMoneyReceiptApplied':False,
        'launchAuthorized':False,'gameLaunched':False,'guiLaunched':False,
        'settingsChanged':False,'authoredLogicChanged':False,'playtestWritten':False,
        'incomeVerified':False,'saveReloadVerified':False,'productionSeedReady':False,
        'recorderEnabled':record_opening,'recorderRunId':plan.get('openingObservation',{}).get('configuration',{}).get('runId')})
    print('One unused Tank economy case prepared; $3000 opening, later $500 receipt staged only, no launch permission.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('inspect','content','assemble'),nargs='?',default='inspect')
    for name in ('component','inspection','retail','out','proposal','candidate'):
        parser.add_argument('--'+name,type=Path)
    parser.add_argument('--record-opening',action='store_true',help='Enable only the bound passive recorder in a fresh opening case')
    args=parser.parse_args()
    if args.action=='inspect':
        print('Offline preparation only. Explicit new outputs required. No game or live receipt action exists.');return
    names=('component','inspection','retail','out') if args.action=='content' else ('proposal','candidate','retail','out')
    if any(getattr(args,n) is None for n in names):parser.error('Explicit '+', '.join(names)+' required')
    if args.action=='content':
        if args.record_opening:parser.error('--record-opening applies only to assemble')
        content(*(getattr(args,n).resolve() for n in names))
    else:
        assemble(*(getattr(args,n).resolve() for n in names),record_opening=args.record_opening)


if __name__=='__main__':main()
