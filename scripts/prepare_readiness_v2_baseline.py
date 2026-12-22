"""One-shot source preservation, never launches application processes."""
import json
from pathlib import Path
import shutil
import subprocess
from archipelago_integration_snapshot import sha

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/archipelago/mission-readiness-v2-20261109-a'
OUT.mkdir(exist_ok=False)
rows=[]
for tag,root in [('integration',ROOT),('authoring',Path('C:/Users/Matt/.codex/worktrees/46e5/GeneralsAP'))]:
    for suffix in ('','tools/logic-foundry'):
        repo=root/suffix
        names=subprocess.check_output(['git','-C',str(repo),'ls-files','-z','--modified','--others','--exclude-standard'],timeout=30).decode().split('\0')
        for name in names:
            p=repo/name
            if not name or not p.is_file():continue
            dest=OUT/'backup'/tag/suffix/name
            dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
            rows.append(dict(path=str(p),sha256=sha(p)))
pins=json.loads((ROOT/'build/archipelago/hold-win-ai-20261109-a/protected-inputs.json').read_text())
for row in pins:
    p=Path(row['path']);rows.append(dict(path=str(p),sha256=sha(p)))
with (OUT/'baseline.json').open('x') as f:json.dump(rows,f,indent=2)
print('Preserved',len(rows),'source/protected input records')
