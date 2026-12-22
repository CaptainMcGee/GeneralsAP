"""Inspect saved combat exports for current-profile candidates; never relabel or merge them."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from archipelago_build_foundry import load_compiler, read


def audit_exports(paths, profile):
    compiler = load_compiler()
    rows = []
    for path in sorted(paths):
        try:
            file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            evidence = read(path)
            if not isinstance(evidence, dict) or evidence.get('kind') != 'combat_lab_evidence':
                rows.append({'path': str(path), 'fileHash': file_hash, 'status': 'not_combat_export'})
                continue
            manifest = evidence.get('manifest', {})
            hashes = manifest.get('fileHashes', {})
            missing, mismatches = [], []
            for relative, expected in profile['inputHashes'].items():
                recorded = [actual for name, actual in hashes.items()
                            if name.replace('\\', '/').endswith('/' + relative)]
                if not recorded:
                    missing.append(relative)
                elif expected not in recorded:
                    mismatches.append(relative)
            correction = profile.get('nativeObjectCorrections')
            if correction and correction['sha256'] not in hashes.values():
                if any(name.replace('\\', '/').endswith('/map.ini') for name in hashes):
                    mismatches.append('nativeObjectCorrections')
                else:
                    missing.append('nativeObjectCorrections')
            candidates, issues = compiler.evidence_counters(evidence, profile)
            status = 'different_combat_profile' if mismatches else 'missing_profile_proof' if missing else (
                'candidate_needs_case_binding_and_live_qualification' if candidates else 'no_qualifying_three_trial_answer')
            rows.append({'path': str(path), 'fileHash': file_hash, 'status': status,
                         'experimentId': manifest.get('experimentId'),
                         'recommendationCount': len(evidence.get('recommendations', [])),
                         'preliminaryCounterCount': len(candidates), 'issueCount': len(issues),
                         'mismatchedInputs': sorted(mismatches), 'missingProfileProof': sorted(missing),
                         'candidateEvidenceIds': [r['evidenceId'] for r in candidates]})
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            rows.append({'path': str(path), 'status': 'unreadable_or_invalid', 'reason': str(exc)})
    return {'schemaVersion': 1, 'kind': 'generalsap_saved_evidence_audit',
            'combatProfileHash': compiler.digest(profile), 'files': rows,
            'statusCounts': dict(sorted(Counter(row['status'] for row in rows).items())),
            'preliminaryCounterCount': sum(row.get('preliminaryCounterCount', 0) for row in rows),
            'acceptedCounterCount': 0, 'mutatedInputs': False,
            'policy': 'This read-only discovery report accepts nothing. Candidates still require explicit manifest-bound case files, conflict checks and combined-game qualification. Duplicate exports are not separate trials.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-root', type=Path, required=True)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    profile = read(args.profile)
    report = audit_exports(args.evidence_root.rglob('*evidence*.json'), profile.get('profile', profile))
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / 'evidence-audit.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    lines = [f"{len(report['files'])} saved files inspected; {report['preliminaryCounterCount']} preliminary current-profile answers."]
    lines += [f'{status}: {count}' for status, count in report['statusCounts'].items()]
    lines += ['No evidence was accepted, rewritten, merged or relabelled.']
    (args.out / 'report.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
