"""Data-only private recorder binding. No preparation, process or launch actions."""
import json
from pathlib import Path
import re
import uuid

BINDINGS = ('seedId', 'slotName', 'sessionNonce', 'sourceHash', 'combatProfileHash')
KEYS = {'schemaVersion', 'enabled', 'runId', 'caseId', *BINDINGS}
FILENAME = 'TankOpeningObservation.json'
NATIVE_FILES = (
    'GeneralsMD/Code/GameEngine/Include/GameLogic/TankOpeningObservation.h',
    'GeneralsMD/Code/GameEngine/Include/GameLogic/ArchipelagoState.h',
    'GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp',
    'GeneralsMD/Code/GameEngine/Source/GameLogic/ScriptEngine/ScriptActions.cpp',
    'GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Update/DockUpdate/SupplyCenterDockUpdate.cpp',
    'GeneralsMD/Code/GameEngine/Source/Common/System/SaveGame/GameState.cpp',
)


def validate(config, case_id, slot):
    if (not isinstance(config, dict) or set(config) != KEYS
            or type(config['schemaVersion']) is not int or config['schemaVersion'] != 1
            or config['enabled'] is not True
            or not isinstance(config['runId'], str)
            or not re.fullmatch('[0-9a-f]{32}', config['runId'])
            or not isinstance(case_id, str) or not re.fullmatch('[A-Za-z0-9_-]{1,128}', case_id)
            or config['caseId'] != case_id):
        raise ValueError('Invalid opening recorder configuration')
    for key in BINDINGS:
        if not isinstance(config[key], str) or not config[key] or config[key] != slot.get(key):
            raise ValueError('Opening recorder binding differs: '+key)
    if config['sessionNonce'] != case_id+'-not-live':
        raise ValueError('Opening recorder case nonce differs')
    money = slot.get('startingMoneyPolicy')
    if (not case_id.startswith('tank-mission04-') or config['seedId'] != 'OFFLINE-'+case_id.upper()
            or config['slotName'] != 'TankSliceReview' or not isinstance(money, dict)
            or type(money.get('initialCash')) is not int or money['initialCash'] != 3000):
        raise ValueError('Opening recorder proposal requires the private $3000 Tank check')
    for key in ('sourceHash', 'combatProfileHash'):
        if not re.fullmatch('[0-9a-f]{64}', config[key]):
            raise ValueError('Invalid opening recorder hash: '+key)
    if len(json.dumps(config).encode('utf-8')) > 4096:
        raise ValueError('Opening recorder configuration exceeds native limit')
    return config


def configuration(case_id, slot, run_id=None):
    return validate({'schemaVersion': 1, 'enabled': True,
        'runId': run_id if run_id is not None else uuid.uuid4().hex,
        'caseId': case_id, **{key: slot.get(key) for key in BINDINGS}}, case_id, slot)


def capability(repo, source_lock):
    hashes = {name: source_lock[str((Path(repo)/name).resolve())] for name in NATIVE_FILES}
    if any(not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value) for value in hashes.values()):
        raise ValueError('Incomplete native recorder source lock')
    return {'schemaVersion': 1, 'sourceHashes': hashes}


def require_candidate(repo, receipt, source_lock):
    expected = capability(repo, source_lock)
    if (receipt.get('openingObservation') != expected or receipt.get('linked') is not True
            or receipt.get('installed') is not False or receipt.get('launched') is not False):
        raise ValueError('Candidate does not declare the matched passive recorder')
    return expected


def read_configuration(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result: raise ValueError('Duplicate recorder configuration key')
            result[key] = value
        return result
    with path.open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096: raise ValueError('Oversized recorder configuration')
    return json.loads(raw, object_pairs_hook=unique)


def check_profile(folder, slot, config=None):
    path = folder/FILENAME
    if config is None:
        if path.exists(): raise ValueError('Private bridge folder contains unexpected files: Undeclared recorder configuration')
        return set()
    validate(config, config.get('caseId') if isinstance(config, dict) else None, slot)
    if not path.is_file() or read_configuration(path) != config:
        raise ValueError('Private recorder configuration differs from the sealed plan')
    return {FILENAME}
