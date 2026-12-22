"""Make a private unchanged MSVC tool copy, without its optional uploader.

No installed file, registry, worker rule or machine environment is changed.
This does not assert a general Microsoft telemetry opt-out contract. The actual
build must still exit naturally with an empty owned job, or it fails.
"""
import argparse
import json
import os
from pathlib import Path
import shutil

from archipelago_build_foundry import REPO, read
from archipelago_integration_snapshot import sha
from archipelago_verify_offline_path import write_new

EXCLUDED={'vctip.exe','vctip.exe.config'}
PROCESS_ENV={'VSCMD_SKIP_SENDTELEMETRY':'1','POWERSHELL_TELEMETRY_OPTOUT':'1',
             'VCPKG_DISABLE_METRICS':'1','DOTNET_CLI_TELEMETRY_OPTOUT':'1'}


def prepare(source, out):
    if out.exists() or not out.is_relative_to((REPO/'build').resolve()):
        raise ValueError('Private tools require a new integration build directory')
    if not all((source/name).is_file() for name in ('cl.exe','link.exe','c1xx.dll','c2.dll','vctip.exe')):
        raise ValueError('Expected complete existing Hostx64/x86 tools')
    files={p.relative_to(source).as_posix():p for p in source.rglob('*') if p.is_file()}
    if any(p.is_symlink() or not p.resolve().is_relative_to(source.resolve()) for p in source.rglob('*')):
        raise ValueError('Linked tool input is not supported')
    if shutil.disk_usage(out.parent).free < sum(p.stat().st_size for p in files.values())+2*1024**3:
        raise ValueError('Insufficient space for independent tools and reserve')
    pins={name:sha(p) for name,p in files.items()}
    out.mkdir(parents=True,exist_ok=False)
    for name,p in files.items():
        if p.name.lower() in EXCLUDED:continue
        dest=out/'bin'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    write_new(out/'manifest.json',{'schemaVersion':1,'kind':'generalsap_private_msvc',
        'sourceDirectory':str(source),'files':{n:h for n,h in pins.items() if Path(n).name.lower() not in EXCLUDED},
        'omitted':{n:h for n,h in pins.items() if Path(n).name.lower() in EXCLUDED},
        'processEnvironment':PROCESS_ENV,'installedToolsModified':False,'workerPolicyChanged':False})
    verify(out)
    print('Private exact-byte MSVC copy prepared; optional VCTIP uploader not copied. Installed tools untouched.')


def verify(directory):
    value=read(directory/'manifest.json')
    if (value.get('schemaVersion')!=1 or value.get('kind')!='generalsap_private_msvc'
            or value.get('processEnvironment')!=PROCESS_ENV
            or set(value.get('omitted',{}))!=EXCLUDED):
        raise ValueError('Unexpected private compiler policy')
    actual={p.relative_to(directory/'bin').as_posix() for p in (directory/'bin').rglob('*') if p.is_file()}
    if actual!=set(value['files']) or any(Path(n).name.lower() in EXCLUDED for n in actual):
        raise ValueError('Private compiler files changed or uploader is present')
    source=Path(value['sourceDirectory'])
    for name,digest in {**value['files'],**value['omitted']}.items():
        if Path(name).is_absolute() or '..' in Path(name).parts or sha(source/name)!=digest:
            raise ValueError('Installed compiler source changed: '+name)
        if name in value['files'] and sha(directory/'bin'/name)!=digest:
            raise ValueError('Private compiler differs from installed bytes: '+name)
    return value


def process_environment():
    os.environ.update(PROCESS_ENV)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    args=p.parse_args();prepare(args.source.resolve(),args.out.resolve())
