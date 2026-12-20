"""Recover historical fight records offline, without changing or approving evidence."""
import argparse
from collections import Counter, defaultdict
import importlib
import json
from pathlib import Path

from archipelago_build_foundry import load_compiler, read
from archipelago_integration_snapshot import sha

CORE = ('schemaVersion', 'experimentId', 'caseId', 'attemptId', 'seed', 'matchupId',
        'attackerId', 'defenderId', 'attackerTemplate', 'defenderTemplate',
        'attackerCount', 'defenderCount', 'attackerUpgrades', 'defenderUpgrades',
        'attackerWeaponSetFlags', 'defenderWeaponSetFlags', 'defenderTier',
        'result', 'elapsedFrames', 'attackerAlive',
        'defenderAlive', 'attackerHealthPct', 'defenderHealthPct',
        'attackerStartHealthPct', 'defenderStartHealthPct', 'evidenceStatus', 'flags')


def records(document):
    for recommendation in document.get('recommendations', []):
        yield from recommendation.get('trials', [])
    yield from document.get('diagnosticAttempts', [])
    for conflict in document.get('conflictingAttempts', []):
        yield from conflict.get('attempts', [])


def identity(row):
    return tuple(row.get(k) for k in ('experimentId', 'caseId', 'attemptId'))


def raw_matches(exported, raw):
    # Review annotations may be stricter than the runtime record; never erase them.
    return (all(exported.get(k) == raw.get(k) for k in CORE)
            and all(exported.get(k) == value for k, value in raw.items() if k != 'reviewReasons')
            and set(raw.get('reviewReasons', [])) <= set(exported.get('reviewReasons', [])))


def bound_cases(document, candidates, hashes):
    compiler = load_compiler()
    allowed = set(document.get('manifest', {}).get('fileHashes', {}).values())
    for path in sorted(candidates):
        if hashes[str(path)] not in allowed:
            continue
        try:
            case_document = read(path)
            rebuilt = compiler.bind_cases(document, case_document, hashes[str(path)])
            return path, case_document, rebuilt
        except (ValueError, KeyError, TypeError):
            continue
    return None, None, None


def proven_source_hashes(manifest, locks, hashes, profile):
    """Follow only hash-bound source-lock references, not today's source files."""
    allowed = set(manifest.get('fileHashes', {}).values())
    found = defaultdict(list)
    for path in locks:
        if hashes[str(path)] not in allowed:
            continue
        source = read(path).get('sources', {})
        for relative, expected in profile['inputHashes'].items():
            matches = {v for k, v in source.items() if k.replace('\\', '/').endswith('/' + relative)}
            if matches:
                found[relative].append({'lock': str(path), 'lockHash': hashes[str(path)],
                                        'hashes': sorted(matches), 'matchesCurrent': matches == {expected}})
    return dict(found)


def same_executable_snapshots(manifest, snapshots, profile):
    executables = {v for k, v in manifest.get('fileHashes', {}).items()
                   if k.replace('\\', '/').endswith('/generalszh.exe')}
    result = []
    for path, snapshot in snapshots:
        if not executables.intersection(v for k, v in snapshot.items()
                                        if k.replace('\\', '/').endswith('/generalszh.exe')):
            continue
        covered = {relative: sorted({v for k, v in snapshot.items()
                                    if k.replace('\\', '/').endswith('/' + relative)})
                   for relative in profile['inputHashes']}
        covered = {k: v for k, v in covered.items() if v}
        if not covered:
            continue
        result.append({'path': str(path), 'coveredInputs': covered,
                       'missingInputs': sorted(set(profile['inputHashes']) - covered.keys()),
                       'mismatchedInputs': sorted(k for k, v in covered.items() if v != [profile['inputHashes'][k]]),
                       'proofKind': 'same_executable_snapshot_not_compilation_attestation'})
    return result


def recover(audit_path, donor, profile_path, out):
    if out.exists() or out.resolve().is_relative_to(donor.resolve()):
        raise ValueError('Recovery requires a new output directory outside the preserved donor')
    compiler = load_compiler()
    evidence = importlib.import_module('_foundry_offline.foundry_evidence')
    audit = read(audit_path)
    profile = read(profile_path)['profile']
    exports = [Path(row['path']) for row in audit['files'] if row['status'] == 'missing_profile_proof']
    build = donor / 'build/archipelago'
    runtime = donor / 'build/win32-vcpkg-playtest/GeneralsMD/Release/UserData/Archipelago'
    # Search frozen cases, source locks and compact result files; never load videos or traces.
    cases = sorted(build.rglob('*.cases.json'))
    locks = sorted(build.rglob('*combat_lab_attacker_resolution_lock.json'))
    locks += [donor / 'Data/Archipelago/combat_lab_attacker_resolution_lock.json']
    locks += sorted((donor / 'Data/Archipelago/combat_lab_attacker_review_history').glob('*.json'))
    snapshot_paths = sorted(p for p in build.rglob('protected*.json') if p.stat().st_size < 3_000_000)
    raw_paths = sorted(p for root in (build, runtime) for p in root.rglob('*.ndjson')
                       if 'CombatLabDetails' not in p.parts and p.stat().st_size < 5_000_000)
    protected = set(exports + cases + locks + raw_paths + snapshot_paths + [audit_path, profile_path])
    # Include authored/source files, settings and ledger in the preservation receipt.
    import subprocess
    for root in (donor, donor / 'tools/logic-foundry'):
        names = subprocess.check_output(['git', '-C', str(root), 'ls-files', '-z',
                                         '--cached', '--others', '--exclude-standard']).decode().split('\0')
        protected.update(root / name for name in names if name and (root / name).is_file())
    protected.update(runtime / name for name in ('CombatLabEncounterLedger.json', 'CombatLabState.json', 'CombatLabManifest.json'))
    protected = {p for p in protected if p.is_file()}
    hashes = {str(p): sha(p) for p in sorted(protected)}
    for row in audit['files']:
        if row['status'] == 'missing_profile_proof' and hashes[row['path']] != row['fileHash']:
            raise ValueError('Export changed since the original audit: ' + row['path'])
    snapshots = []
    for path in snapshot_paths:
        document = read(path)
        if isinstance(document, dict):
            snapshots.append((path, {k: v for k, v in document.items() if isinstance(v, str)}))
    raw_index = defaultdict(list)
    malformed = []
    for path in raw_paths:
        for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
            try:
                row = json.loads(line)
                if isinstance(row, dict) and row.get('attemptId'):
                    raw_index[identity(row)].append((path, number, row))
            except (ValueError, TypeError):
                malformed.append({'path': str(path), 'line': number})
    recovered = {}
    summaries = []
    for path in exports:
        document = read(path)
        manifest = document.get('manifest', {})
        valid_manifest = manifest.get('experimentId') == compiler.digest({k: v for k, v in manifest.items() if k != 'experimentId'})
        case_path, case_document, rebuilt = bound_cases(document, cases, hashes)
        by_case = {c['caseId']: c for c in case_document['cases']} if case_document else {}
        transitive = proven_source_hashes(manifest, locks, hashes, profile)
        row_summary = {'path': str(path), 'fileHash': hashes[str(path)],
                       'manifestValid': valid_manifest, 'experimentId': manifest.get('experimentId'),
                       'caseFile': str(case_path) if case_path else None,
                       'constituentExperiments': document.get('constituentExperiments', []),
                       'transitiveSourceProof': transitive,
                       'supplementalSourceSnapshots': same_executable_snapshots(manifest, snapshots, profile),
                       'remainingSourceProof': sorted(set(profile['inputHashes']) - {
                           relative for relative, expected in profile['inputHashes'].items()
                           if any(k.replace('\\', '/').endswith('/' + relative) and v == expected
                                  for k, v in manifest.get('fileHashes', {}).items())
                           or (relative in transitive and all(p['matchesCurrent'] for p in transitive[relative]))}),
                       'records': [], 'series': []}
        rebound = {identity(r): r for r in records(rebuilt or {})}
        for row in records(document):
            rid = compiler.digest([*identity(row), {k: row.get(k) for k in CORE}])
            matches = [(p, n) for p, n, raw in raw_index[identity(row)] if raw_matches(row, raw)]
            case = by_case.get(row.get('caseId'))
            case_ok = bool(valid_manifest and case and identity(row) in rebound and evidence.valid_record(row, manifest['experimentId']))
            status = 'historical_record_verified' if case_ok and matches else 'export_only_or_unbound'
            entry = recovered.setdefault(rid, {'recordId': rid, 'record': row, 'exportPaths': [],
                                               'rawSources': [], 'caseFiles': [], 'status': status,
                                               'currentProfileAccepted': False})
            entry['exportPaths'].append(str(path))
            entry['rawSources'] = sorted({(r['path'], r['line']) for r in entry['rawSources']} | {(str(p), n) for p, n in matches})
            entry['rawSources'] = [{'path': p, 'line': n} for p, n in entry['rawSources']]
            if case_ok:
                entry['caseFiles'] = sorted(set(entry['caseFiles']) | {str(case_path)})
                entry['purpose'] = case.get('purpose')
                entry['speed'] = manifest.get('settings', {}).get('CombatLab', {}).get('SimulationSpeed')
            if status == 'historical_record_verified':
                entry['status'] = status
            row_summary['records'].append(rid)
        for series in (rebuilt or {}).get('recommendations', []):
            trials = series['trials']
            answer, reason = evidence.classify(trials)
            row_summary['series'].append({k: series.get(k) for k in (
                'attackerLabel', 'defenderLabel', 'tier', 'attackerCount', 'defenderCount',
                'untestedAttackerVariants', 'untestedDefenderVariants')} | {
                    'historicalAnswer': answer, 'reason': reason, 'trialCount': len(trials),
                    'trialCaseIds': [r['caseId'] for r in trials], 'currentProfileAccepted': False})
        summaries.append(row_summary)
    values = sorted(recovered.values(), key=lambda r: r['recordId'])
    # These are diagnostic comparisons, not extra calibration seeds or counter trials.
    speed_groups = defaultdict(list)
    for entry in values:
        row = entry['record']
        if row.get('matchupId', '').startswith('SF18-') and entry.get('purpose') == 'diagnostic':
            speed_groups[(row['matchupId'], row['caseId'], row['seed'])].append(entry)
    speed_pairs = []
    metrics = ('result', 'elapsedFrames', 'attackerAlive', 'defenderAlive', 'attackerHealthPct', 'defenderHealthPct')
    for (matchup, case_id, seed), entries in sorted(speed_groups.items()):
        by_speed = {str(e.get('speed')): e for e in entries}
        if len(entries) == 2 and set(by_speed) == {'1', '2'}:
            differences = [k for k in metrics if by_speed['1']['record'][k] != by_speed['2']['record'][k]]
            speed_pairs.append({'matchupId': matchup, 'caseId': case_id, 'seed': seed,
                                'metricsEqual': not differences, 'differentMetrics': differences,
                                'recordIds': [by_speed[s]['recordId'] for s in ('1', '2')],
                                'currentProfileAccepted': False})
    changed = [p for p, expected in hashes.items() if not Path(p).is_file() or sha(Path(p)) != expected]
    report = {'schemaVersion': 1, 'kind': 'generalsap_historical_evidence_recovery',
              'policy': 'Historical recovery only. Never rewrite manifests, approve counters, merge builds/seeds, or promote diagnostic fights.',
              'exportCount': len(exports), 'uniqueRecordCount': len(values),
              'recordStatusCounts': dict(Counter(r['status'] for r in values)),
              'purposeCounts': dict(Counter(r.get('purpose', 'unbound') for r in values)),
              'evidenceStatusCounts': dict(Counter(r['record'].get('evidenceStatus', 'missing') for r in values)),
              'currentProfileCounterCount': 0, 'malformedRawLines': malformed,
              'historicalMatchedSpeedPairs': speed_pairs,
              'files': summaries, 'protectedInputCount': len(hashes), 'changedInputs': changed}
    out.mkdir(parents=True, exist_ok=False)
    for name, value in (('recovery.json', report), ('historical-records.json', {
            'schemaVersion': 1, 'kind': 'generalsap_historical_records_not_approved', 'records': values}),
            ('protected-inputs.json', hashes)):
        (out / name).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n', encoding='utf-8')
    lines = [f"{len(exports)} exports; {len(values)} distinct saved records.",
             f"Record verification: {report['recordStatusCounts']}", f"Purposes: {report['purposeCounts']}",
             'No current-profile counters approved. Original data and settings untouched.',
             f"{len(hashes)} inputs rehashed; {len(changed)} changed.", '']
    for row in summaries:
        lines += [str(Path(row['path']).relative_to(build)),
                  f"  manifest valid={row['manifestValid']}; frozen case file={row['caseFile']}; records={len(row['records'])}",
                  f"  remaining current-profile source proofs={len(row['remainingSourceProof'])}"]
        for series in row['series']:
            lines.append(f"  Historical only: {series['attackerLabel']} vs {series['defenderLabel']}, {series['tier']}: {series['historicalAnswer']} ({series['trialCount']} trials)")
    (out / 'report.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines[:6]))
    if changed:
        raise SystemExit('Protected inputs changed; recovery must not be accepted')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('audit', 'donor', 'profile', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    recover(args.audit, args.donor, args.profile, args.out)


if __name__ == '__main__':
    main()
