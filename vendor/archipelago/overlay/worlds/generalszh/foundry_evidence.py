"""Versioned Combat Lab records, manifests, and conservative recommendations."""
from __future__ import annotations

import configparser
import hashlib
import json
import math
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2
SIZE_FACTORS = {"smaller": 0.75, "current": 1.0, "larger": 1.25}
OUTCOMES = {"win", "loss", "mutual_destruction", "timeout", "cannot_answer"}
STATUSES = {"usable", "needs_review", "invalid_setup"}


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def file_digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def read_config(path: Path) -> configparser.ConfigParser:
    config = configparser.ConfigParser(interpolation=None)
    config.optionxform = str
    config.read(path, encoding="utf-8")
    return config


def case_identity(row: dict[str, Any]) -> str:
    # Route labels are aliases; physical setup, seed, and policies define a fight.
    fields = ("attackerTemplate", "defenderTemplate", "attackerCount", "defenderCount",
              "attackerUpgrades", "defenderUpgrades", "attackerWeaponSetFlags", "defenderWeaponSetFlags",
              "defenderTier", "seed", "attackerFormationPerLine", "defenderFormationPerLine", "engagementDistance")
    setup = {key: row.get(key, [] if key.endswith(("Upgrades", "Flags")) else 0) for key in fields}
    # Legacy cases remain readable, but cannot stand in for a newly approved sizing policy.
    if "attackerSizingPolicyId" in row:
        setup["attackerSizingPolicyId"] = row["attackerSizingPolicyId"]
    if row.get("attackerMicro", "none") != "none":
        setup["attackerMicro"] = row["attackerMicro"]
    return digest(setup)


def valid_record(row: Any, experiment_id: str | None = None, case_id: str | None = None) -> bool:
    if not isinstance(row, dict) or row.get("schemaVersion") != SCHEMA_VERSION:
        return False
    strings = ("experimentId", "caseId", "matchupId", "attackerId", "defenderId", "attackerTemplate", "defenderTemplate")
    if any(not isinstance(row.get(key), str) or not row[key] for key in strings):
        return False
    if row.get("result") not in OUTCOMES or row.get("evidenceStatus") not in STATUSES:
        return False
    for key in ("seed", "elapsedFrames", "attackerCount", "defenderCount", "attackerAlive", "defenderAlive"):
        if type(row.get(key)) is not int or row[key] < 0:
            return False
    if any(row[key] <= 0 for key in ('seed', 'attackerCount', 'defenderCount')):
        return False
    for key in ("attackerHealthPct", "defenderHealthPct", "attackerStartHealthPct", "defenderStartHealthPct"):
        number = row.get(key)
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number) or number < 0:
            return False
    return (experiment_id is None or row["experimentId"] == experiment_id) and (case_id is None or row["caseId"] == case_id)


def evidence_status(row: dict[str, Any]) -> str:
    if not valid_record(row):
        return "invalid_setup"
    if row["evidenceStatus"] == "invalid_setup":
        return "invalid_setup"
    flags = set(str(row.get("flags", "")).split(","))
    if "settle_deadline" in flags or row.get("reviewReasons") or row["result"] == "timeout":
        return "needs_review"
    return row["evidenceStatus"]


def classify(trials: list[dict[str, Any]]) -> tuple[str, str]:
    unique = {row.get("seed"): row for row in trials}
    if len(unique) != 3 or len(trials) != 3 or any(evidence_status(row) != "usable" for row in trials):
        return "uncertain", "Three usable trials with different seeds are required."
    if any(abs(row[key] - 100) > .01 for row in trials for key in ('attackerStartHealthPct', 'defenderStartHealthPct')):
        return "uncertain", "Both armies must start at full health."
    if all(row["result"] in {"win", "mutual_destruction"} and row["defenderAlive"] == 0 for row in trials):
        return "clears", "All three armies cleared the patrol."
    damage = [max(0.0, 100.0 - row["defenderHealthPct"] / max(row["defenderStartHealthPct"], 0.001) * 100.0) for row in trials]
    if all(value >= 75 for value in damage) and any(row["result"] == "loss" for row in trials):
        return "partial", "All three armies removed at least 75% of patrol health; replacement troops would be needed."
    if all(row["result"] == "loss" for row in trials) and all(value < 75 for value in damage):
        return "poor", "All three armies lost and removed less than 75% of patrol health."
    return "uncertain", "The trials disagree or do not establish a settled answer."


def experiment_manifest(runtime: Path, ini: Path, arena: Path, source_paths: list[Path],
                        installed_ini: Path | None = None, hash_cache: dict | None = None) -> dict[str, Any]:
    config = read_config(ini)
    settings = {section: dict(config[section]) for section in config.sections()}
    for key in ("ExperimentId", "ManifestPath", "BatchId", "ResultPath", "DetailPath", "RemainingEncounterBudget", "AttemptSessionId"):
        settings.get("CombatLab", {}).pop(key, None)
    files = [runtime / "generalszh.exe", arena, arena.with_name("map.ini"), ini.with_suffix(".cases.json"), *source_paths]
    installed_ini = installed_ini or ini
    files += sorted(path for path in (runtime / "Data").rglob("*") if path.is_file() and path.suffix.lower() == ".ini" and path != installed_ini)
    files += sorted(runtime.glob("*.big"))
    def hashed(path: Path) -> str:
        if hash_cache is None:
            return file_digest(path)
        stat = path.stat()
        key = str(path.resolve())
        stamp = (stat.st_size, stat.st_mtime_ns)
        if key not in hash_cache or hash_cache[key][:2] != stamp:
            hash_cache[key] = (*stamp, file_digest(path))
        return hash_cache[key][2]
    hashes = {str(path.resolve()): hashed(path) for path in dict.fromkeys(files) if path.is_file()}
    if installed_ini != ini:
        # Preparing a batch must not install it just to predict its identity.
        hashes[str(installed_ini.with_suffix(".cases.json").resolve())] = hashes.pop(str(ini.with_suffix(".cases.json").resolve()))
    manifest = {"schemaVersion": SCHEMA_VERSION, "kind": "combat_lab_experiment", "settings": settings, "fileHashes": hashes}
    manifest["experimentId"] = digest(manifest)
    return manifest


def build_evidence(manifest: dict[str, Any], cases: list[dict[str, Any]], records: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep completed suspect attempts, but never turn them into counter advice."""
    expected = {case["caseId"]: case for case in cases}
    complete: dict[str, dict[str, Any]] = {}
    attempts: dict[str, dict[str, dict[str, Any]]] = {}
    rejected = 0
    for row in records:
        if not valid_record(row, manifest["experimentId"]) or row["caseId"] not in expected:
            rejected += 1
            continue
        case = expected[row["caseId"]]
        if row.get("attackerMicro", "none") != case.get("attackerMicro", "none"):
            rejected += 1
            continue
        if any(row[key] != case[key] for key in ("seed", "attackerCount", "defenderCount", "attackerTemplate", "defenderTemplate")) or row["matchupId"] != case["id"]:
            rejected += 1
            continue
        if any(key in case and row[key] != case[key] for key in ("attackerId", "defenderId")):
            rejected += 1
            continue
        attempts.setdefault(row["caseId"], {})[digest(row)] = row
    conflicts = []
    for cid, distinct in sorted(attempts.items()):
        # Pick a stable display record, never a preferred outcome. Every distinct
        # attempt stays in the export and conflicting cases cannot become advice.
        rows = [distinct[key] for key in sorted(distinct)]
        row, case = rows[0], expected[cid]
        reasons = list(row.get("reviewReasons", []))
        if len(rows) > 1:
            reasons.append("conflicting_completed_attempts")
            conflicts.append({"caseId": cid, "attempts": rows})
        if "settle_deadline" in str(row.get("flags", "")).split(','):
            reasons.append('delayed_damage_had_not_settled')
        if row['result'] == 'timeout':
            reasons.append('fight_did_not_finish_before_time_limit')
        normalized = {**row, "reviewReasons": sorted(set(reasons))}
        complete[cid] = {**normalized, "evidenceStatus": evidence_status(normalized),
            "attackerLabel": case.get("attackerLabel", row["attackerTemplate"]),
            "defenderLabel": case.get("defenderLabel", row["defenderTemplate"]),
            "defenderTier": case["defenderTier"]}
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for case in cases:
        if case.get("purpose") != "calibration":
            continue
        for size in case.get("sizes", ["current"]):
            groups.setdefault((case.get("baseMatchupId", case["id"]), size), []).append(case)
    recommendations = []
    for (base, size), setups in groups.items():
        trials = [complete[case["caseId"]] for case in setups if case["caseId"] in complete]
        answer, reason = classify(trials)
        first = setups[0]
        recommendations.append({
            "id": digest([manifest["experimentId"], base, size]), "baseMatchupId": base,
            "attackerId": first["attackerId"], "defenderId": first["defenderId"],
            "attackerLabel": first.get("attackerLabel", first["attackerId"]),
            "defenderLabel": first.get("defenderLabel", first["defenderId"]) + (" / " + first["defenderVariantLabel"] if first.get("defenderVariantLabel") else ""),
            "attackerVariants": first.get("attackerVariants", [first.get("attackerSourceTemplate", first["attackerTemplate"])]),
            "defenderVariants": first.get("defenderVariants", [first.get("defenderSourceTemplate", first["defenderTemplate"])]),
            "untestedAttackerVariants": first.get("untestedAttackerVariants", []),
            "untestedDefenderVariants": first.get("untestedDefenderVariants", []),
            "defenderFoundryIds": first.get("defenderFoundryIds", []),
            "representedMatchupIds": sorted({mid for case in setups for mid in
                case.get("representedMatchupIds", [case.get("baseMatchupId", case["id"])])}),
            "representedRoutes": sorted({digest(route): route for case in setups for route in
                case.get("representedRoutes", [])}.values(), key=digest),
            "tier": first["defenderTier"], "size": size, "sizingApproved": size == "current",
            "attackerCount": first["attackerCount"], "defenderCount": first["defenderCount"],
            "attackerBaseBudget": first.get('attackerBaseBudget'),
            "attackerPurchaseCredits": first.get('attackerEstimatedCredits'),
            "attackerAddonPurchaseCredits": first.get('attackerAddonPurchaseCredits', 0),
            "attackerActualPurchaseCosts": first.get('attackerActualPurchaseCosts', []),
            "attackerCategory": first.get("attackerArchetype", "unknown"),
            "answer": answer, "reason": reason, "trials": trials,
        })
    retry = [row["caseId"] for row in complete.values() if row["evidenceStatus"] != "usable"]
    return {"schemaVersion": SCHEMA_VERSION, "kind": "combat_lab_evidence", "manifest": manifest,
            "recommendations": recommendations, "retryCaseIds": retry,
            "incompleteCaseIds": sorted(set(expected) - set(complete)), "rejectedRecords": rejected,
            "conflictingAttempts": conflicts,
            "diagnosticAttempts": [row for cid, row in complete.items() if expected[cid].get("purpose") != "calibration"]}


def sizing_review(document: dict[str, Any]) -> dict[str, Any]:
    """Proposals are shared rules, never per-opponent attempts to force winners."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in document["recommendations"]:
        groups.setdefault((row["tier"], row["attackerCategory"]), []).append(row)
    proposals, gaps = [], []
    for (tier, category), rows in groups.items():
        bases = {row["baseMatchupId"] for row in rows}
        if len(bases) < 2 or any(row["answer"] == "uncertain" for row in rows):
            gaps.append({"tier": tier, "category": category, "reason": "At least two different pilot matchups with three usable trials at each size are needed."})
            continue
        by_size = {size: [row for row in rows if row["size"] == size] for size in SIZE_FACTORS}
        if any(len(subset) != len(bases) for subset in by_size.values()):
            gaps.append({"tier": tier, "category": category, "reason": "A size comparison is missing."})
            continue
        factor = 1.0
        if all(row["answer"] == "clears" for row in by_size["smaller"] + by_size["current"]):
            factor = 0.75
        elif all(row["answer"] == "poor" for row in by_size["current"]) and all(row["answer"] == "clears" for row in by_size["larger"]):
            factor = 1.25
        if factor != 1.0:
            proposals.append({"tier": tier, "category": category, "budgetFactor": factor,
                              "approved": False, "evidenceIds": [row["id"] for row in rows],
                              "counts": [{"matchup": row["baseMatchupId"], "size": row["size"], "count": row["attackerCount"], "answer": row["answer"]} for row in rows]})
    return {"currentRuleRetained": True, "proposedSharedAdjustments": proposals, "gaps": gaps}
