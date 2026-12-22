"""Mission proof admission, separate from camp trials and AP item ownership.

No native whole-mission observation contract is qualified yet. Empty registries
are intentional: an evidence label or self-declared success cannot enable a rule.
"""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import re

from .foundry_evidence import digest


MISSION_EVIDENCE_RECORDS: dict[str, dict] = {}
APPROVED_MISSION_EVIDENCE_HASHES: dict[str, str] = {}
CURRENT_MISSION_CONTEXTS: dict[tuple[str, str], dict] = {}
OBSERVATION_VERIFIERS: dict = {}
OBSERVATION_LIMIT = 512 * 2048  # Existing bounded recorder envelope, not a Hold timer.
CONTEXT_KEYS = {'executableSha256', 'mapSha256', 'loadedDataSha256', 'observationContractId'}


@dataclass(frozen=True)
class MissionObservationCheck:
    complete: bool
    setup_valid: bool
    stage_established: bool
    issues: tuple[str, ...]


def route_identity(alternative):
    return {'mapKey': alternative.map_key, 'stage': alternative.stage,
            'general': alternative.general, 'unitIds': sorted(alternative.unit_ids),
            'sciences': sorted(alternative.sciences)}


def _hash(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def validate_route_evidence(alternative, bundle):
    """Admit only reviewed exact bytes, current sources and a real verifier result.

    Freshness means matching content/runtime identities, not an arbitrary age.
    Trusted contexts and approved digests are supplied by shipped source, never
    taken from an imported evidence file's own approval or success claims.
    """
    if (not isinstance(bundle, dict)
            or bundle.get('sourceHash') != digest(bundle.get('authoredSource'))
            or bundle.get('combatProfileHash') != digest(bundle.get('combatProfile'))):
        raise ValueError('Mission evidence requires the current verified content and combat profile')
    record = MISSION_EVIDENCE_RECORDS.get(alternative.evidence_ref)
    fields = {'schemaVersion', 'kind', 'evidenceId', 'route', 'sourceHash',
              'combatProfileHash', 'context', 'runId', 'observation', 'observationSha256'}
    if (not isinstance(record, dict) or set(record) != fields
            or type(record['schemaVersion']) is not int or record['schemaVersion'] != 1
            or record['kind'] != 'generalsap_mission_evidence'
            or record['evidenceId'] != alternative.evidence_ref
            or record['route'] != route_identity(alternative)
            or not isinstance(record['runId'], str) or not record['runId'].strip()
            or len(record['runId']) > 128
            or not isinstance(record['observation'], str)):
        raise ValueError('Missing or malformed exact mission evidence')
    try:
        observation = record['observation'].encode('utf-8')
    except UnicodeError as exc:
        raise ValueError('Invalid mission observation encoding') from exc
    if (not observation or len(observation) > OBSERVATION_LIMIT
            or not _hash(record['observationSha256'])
            or hashlib.sha256(observation).hexdigest() != record['observationSha256']):
        raise ValueError('Mission observation is missing, oversized or changed')
    approved = APPROVED_MISSION_EVIDENCE_HASHES.get(alternative.evidence_ref)
    if not _hash(approved) or digest(record) != approved:
        raise ValueError('Mission evidence bytes have not been independently approved')
    if (record['sourceHash'] != bundle['sourceHash']
            or record['combatProfileHash'] != bundle['combatProfileHash']):
        raise ValueError('Mission evidence uses stale content or combat settings')
    current = CURRENT_MISSION_CONTEXTS.get((alternative.map_key, alternative.general))
    if (not isinstance(current, dict) or set(current) != CONTEXT_KEYS
            or any(not _hash(current[k]) for k in CONTEXT_KEYS - {'observationContractId'})
            or not isinstance(current['observationContractId'], str)
            or not current['observationContractId']
            or record['context'] != current):
        raise ValueError('Mission map, executable, loaded data or observation contract is unverified or stale')
    verifier = OBSERVATION_VERIFIERS.get(current['observationContractId'])
    if not callable(verifier):
        from .mission_recorder import CONTRACT_ID, inspect_mission_observations
        if current['observationContractId'] == CONTRACT_ID:
            expected = {key: deepcopy(record[key]) for key in (
                'route', 'sourceHash', 'combatProfileHash', 'context', 'runId')}
            try:
                diagnostic = inspect_mission_observations(observation, expected)
            except (ValueError, KeyError, TypeError, UnicodeError) as exc:
                raise ValueError('Malformed or incomplete native Tank recording') from exc
            raise ValueError('Unqualified native Tank recording: ' + ', '.join(diagnostic.issues))
        raise ValueError('No qualified native observer can establish this mission stage')
    expected = {key: deepcopy(record[key]) for key in (
        'route', 'sourceHash', 'combatProfileHash', 'context', 'runId')}
    try:
        checked = verifier(observation, expected)
    except Exception as exc:
        raise ValueError('Native mission evidence verification failed') from exc
    if (not isinstance(checked, MissionObservationCheck)
            or any(type(value) is not bool or not value for value in (
                checked.complete, checked.setup_valid, checked.stage_established))
            or not isinstance(checked.issues, tuple) or checked.issues):
        raise ValueError('Mission observations are incomplete, questionable or do not establish this stage')
