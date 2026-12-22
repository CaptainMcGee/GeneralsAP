"""Synthetic local bridge/native data path only; never connects or launches a game."""
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from archipelago_tank_slice_checks import check, fixture, REPO

def main():
    out=Path(sys.argv[1]).resolve()
    if out.exists() or not out.is_relative_to(REPO/'build/archipelago'):raise ValueError('Use fresh output')
    out.mkdir()
    individual = len(sys.argv)==3 and sys.argv[2]=='--individual'
    work = len(sys.argv)==3 and sys.argv[2]=='--work'
    support = len(sys.argv)==3 and sys.argv[2]=='--support'
    traps = len(sys.argv)==3 and sys.argv[2]=='--traps'
    pool = len(sys.argv)==3 and sys.argv[2]=='--pool'
    shared = len(sys.argv)==3 and sys.argv[2]=='--shared-cash'
    # Existing component builder with pinned combat settings and synthetic identity.
    from test_foundry_registered_world import synthetic_bundle
    from archipelago_verify_offline_path import write_new
    if pool or shared:
        from test_reward_registered_world import package_bundle
        from archipelago_package_foundry import stage
        mode='individual_shared' if shared else 'individual_general'
        stage(package_bundle(mode,traps=5),out/'ap-package')
        slot=out/'ap-slot.json'
        check([sys.executable,'-B',REPO/'scripts/tests/test_reward_registered_world.py','--worker',out/'ap-package',slot,mode,'5',str(2500 if shared else -1)],out/'ap-world')
    else:
        component=out/'component.json';write_new(component,synthetic_bundle(root_count=32))
        slot=out/'slot.json';fixture(component,slot)
    if traps:
        from dataclasses import replace
        from _foundry_offline.permanent_rewards import RewardPolicy
        from _foundry_offline.sequential_traps import policy, chosen_delay_frames
        write_new(out/'trap-policy.json',policy(replace(RewardPolicy(),trap_percent=5)))
        p=policy(replace(RewardPolicy(),trap_percent=5))
        from _foundry_offline.work_rewards import policy as work_policy
        from _foundry_offline.unit_support_rewards import policy as support_policy
        write_new(out/'work-policy.json',work_policy(RewardPolicy()))
        write_new(out/'support-policy.json',support_policy(RewardPolicy()))
        write_new(out/'trap-delay-vectors.json',[
            {'seed':seed,'slot':slot,'sequence':seq,'kind':kind,'delay':chosen_delay_frames(seed,slot,seq,kind,p)}
            for seed,slot in [('seed','slot'),('a:b','c'),('a','b:c'),('s\u00e9ed','slot')]
            for seq in [0,17,2147483647] for kind in ['production_delay','radar_interference']])
    if work:
        from _foundry_offline.permanent_rewards import RewardPolicy
        from _foundry_offline.work_rewards import policy
        write_new(out/'work-policy.json',policy(RewardPolicy()))
    if support:
        from _foundry_offline.permanent_rewards import RewardPolicy
        from _foundry_offline.unit_support_rewards import policy
        write_new(out/'support-policy.json',policy(RewardPolicy()))
        from _foundry_offline.work_rewards import policy as work_policy
        write_new(out/'work-policy.json',work_policy(RewardPolicy()))
    os.environ.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
                      DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1',MSBUILDDISABLENODEREUSE='1')
    exe=Path('C:/Program Files/dotnet/dotnet.exe');project=REPO/'scripts/tests/bridge_receipts/BridgeReceiptTests.csproj'
    feed=out/'empty-feed';feed.mkdir()
    flags=['-p:BaseIntermediateOutputPath='+str(out/'obj')+'/', '-p:UseSharedCompilation=false',
           '-p:MSBuildEnableWorkloadResolver=false','-nodeReuse:false']
    check([exe,'restore',project,'--source',feed,'--disable-parallel',*flags],out/'restore')
    check([exe,'build',project,'--no-restore','-c','Release','-o',out/'bin',*flags],out/'build')
    check([exe,out/'bin/BridgeReceiptTests.dll','--shared-cash-contracts' if shared else '--pool-contracts' if pool else '--trap-contracts' if traps else '--support-contracts' if support else '--work-contracts' if work else '--individual-contracts' if individual else '--money-contracts',slot,out],out/'bridge')
    check([sys.executable,'-B',REPO/'scripts/tests/check_reward_native.py','--out',out/'native',
           '--toolchain',REPO/'build/archipelago/tank-slice-resume-20261026-a/private-msvc',
           '--pool-inbound' if pool or shared else '--trap-inbound' if traps else '--support-inbound' if support else '--work-inbound' if work else '--individual-inbound' if individual else '--money-inbound',out/('pool-inbound.json' if pool or shared else 'trap-inbound.json' if traps else 'support-inbound.json' if support else 'work-inbound.json' if work else 'individual-inbound.json' if individual else 'money-inbound.json')],out/'native-worker')
    label='AP-pool' if pool else 'sequential-trap' if traps else 'discount/capture' if support else 'production/repair' if work else 'individual-unit' if individual else 'money'
    if shared:
        check([sys.executable,'-B',REPO/'scripts/tests/check_reward_native.py','--out',out/'native-owned',
               '--toolchain',REPO/'build/archipelago/tank-slice-resume-20261026-a/private-msvc',
               '--individual-inbound',out/'shared-owned/individual-inbound.json'],out/'native-owned-worker',180)
        label='shared-unit/custom-cash'
    print('Synthetic managed/native '+label+' data path passed; this is not qualified production generation.')

if __name__=='__main__':main()
