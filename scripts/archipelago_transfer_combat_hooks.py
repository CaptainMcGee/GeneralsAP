"""One-shot mechanical transfer of inspected AI hooks, without the lab runner."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--target', required=True, type=Path)
    parser.add_argument('--backup', required=True, type=Path)
    parser.add_argument('--only', action='append', help='Transfer only this whitelisted engine-relative file')
    args = parser.parse_args()
    files = (
        'Include/GameLogic/AIGuard.h', 'Include/GameLogic/Module/AIUpdate.h',
        'Source/GameLogic/AI/AIStates.cpp', 'Source/GameLogic/AI/AIGuard.cpp',
        'Source/GameLogic/Object/Update/AIUpdate.cpp',
        'Source/GameLogic/Object/Update/MobMemberSlavedUpdate.cpp',
        'Source/GameLogic/Object/Collide/SquishCollide.cpp',
        'Source/GameLogic/Object/Update/PointDefenseLaserUpdate.cpp',
        'Source/GameLogic/Object/Die/EjectPilotDie.cpp',
        'Source/GameLogic/Object/WeaponSet.cpp',
    )
    prefix = 'GeneralsMD/Code/GameEngine/'
    prepared = {}
    for name in files:
        if args.only and name not in args.only:
            continue
        relative = prefix + name
        status = subprocess.check_output(['git', '-C', str(args.target), 'status', '--porcelain', '--', relative])
        if status:
            raise ValueError('Preserve existing target edits; mechanical transfer refused: ' + relative)
        text = (args.source / relative).read_text(encoding='utf-8')
        text = text.replace('TheCombatLabRunner', 'TheAPCombatBehavior').replace('GameLogic/CombatLabRunner.h', 'GameLogic/APCombatBehavior.h')
        text = text.replace('TheUnlockableCheckSpawner->isCampPaladinPointDefense', 'TheAPCombatBehavior->isCampPaladinPointDefense')
        text = text.replace('TheUnlockableCheckSpawner->getPointDefenseRecoveryFrames', 'TheAPCombatBehavior->getPointDefenseRecoveryFrames')
        if name.endswith('AIStates.cpp'):
            text = text.replace('|| source->isKindOf(KINDOF_PRODUCED_AT_HELIPAD)',
                '|| (TheAPCombatBehavior->isParticipant(source) && source->isKindOf(KINDOF_PRODUCED_AT_HELIPAD))')
            text = text.replace('&& !source->isKindOf(KINDOF_PRODUCED_AT_HELIPAD)',
                '&& !(TheAPCombatBehavior->isParticipant(source) && source->isKindOf(KINDOF_PRODUCED_AT_HELIPAD))')
            text = text.replace('&& source->isKindOf(KINDOF_AIRCRAFT)\n',
                '&& TheAPCombatBehavior->isParticipant(source)\n\t\t\t\t&& source->isKindOf(KINDOF_AIRCRAFT)\n')
        if name == 'Source/GameLogic/Object/Update/AIUpdate.cpp':
            text = text.replace('TheAPCombatBehavior->recordAIUpdate( getObject(), FALSE );',
                                'TheAPCombatBehavior->updateObject( getObject() );')
        if name.endswith('MobMemberSlavedUpdate.cpp'):
            text = text.replace('if ( primaryVictim != nullptr && primaryVictim->isEffectivelyDead() )',
                                'if ( labCombat && primaryVictim != nullptr && primaryVictim->isEffectivelyDead() )')
        prepared[relative] = text
    args.backup.mkdir(parents=True, exist_ok=False)
    receipt = {}
    for relative, text in prepared.items():
        target = args.target / relative
        original = target.read_bytes()
        backup = args.backup / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(original)
        target.write_text(text, encoding='utf-8', newline='\n')
        receipt[relative] = {'before': hashlib.sha256(original).hexdigest(),
                             'after': hashlib.sha256(target.read_bytes()).hexdigest(),
                             'donor': hashlib.sha256((args.source / relative).read_bytes()).hexdigest()}
    (args.backup / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
