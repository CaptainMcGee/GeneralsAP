#!/usr/bin/env python3
"""Audit the item/location framework PR for scope drift."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]

ALLOWED_FILE_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"^\.gitignore$",
        r"^\.gitmodules$",
        r"^\.github/workflows/build-toolchain\.yml$",
        r"^\.github/workflows/check-replays\.yml$",
        r"^\.github/workflows/validate-archipelago-data\.yml$",
        r"^ARCHIPELAGO_CONTEXT_INDEX\.md$",
        r"^TESTING\.md$",
        r"^Data/Archipelago/(README\.md|Slot-Data-Format\.md|release_manifest_schema\.json)$",
        r"^Data/Archipelago/options_schema\.yaml$",
        r"^Data/Archipelago/bridge_fixtures/human_demo_(tank|all_generals)\.json$",
        r"^Data/Archipelago/logic_contracts/(README\.md|capability_sources_schema\.json|logic_foundry_export_schema\.json|mission_gate_schema\.json|requirement_aliases\.json)$",
        r"^Data/Archipelago/logic_contracts/fixtures/(example_logic_contracts|logic_foundry_export_fixture)\.json$",
        r"^Data/Archipelago/location_families/(README\.md|authoring_schema\.json|capacity_targets\.json|catalog\.json|enable_criteria\.json|runtime_persistence_contract\.json)$",
        r"^Data/Archipelago/location_families/fixtures/example_candidates\.json$",
        r"^Core/GameEngine/Include/Common/(AudioSettings|MessageStream|OptionPreferences|ThingTemplate)\.h$",
        r"^Core/GameEngine/Include/GameClient/(CommandXlat|ControlBar|Gadget|GadgetPushButton)\.h$",
        r"^Core/GameEngine/Include/GameLogic/Damage\.h$",
        r"^Core/GameEngine/Source/Common/(CommandLine|MessageStream|OptionPreferences)\.cpp$",
        r"^Core/GameEngine/Source/Common/Audio/GameAudio\.cpp$",
        r"^Core/GameEngine/Source/Common/System/Debug\.cpp$",
        r"^Core/GameEngine/Source/Common/Thing/ThingTemplate\.cpp$",
        r"^Core/GameEngine/Source/GameClient/(Display|RadiusDecal|View)\.cpp$",
        r"^Core/GameEngine/Source/GameClient/GUI/ControlBar/(ControlBar|ControlBarCommand)\.cpp$",
        r"^Core/GameEngine/Source/GameClient/GUI/GUICallbacks/(ControlBarPopupDescription|InGameChat)\.cpp$",
        r"^Core/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/ChallengeMenu\.cpp$",
        r"^Core/GameEngine/Source/GameClient/GUI/Gadget/GadgetPushButton\.cpp$",
        r"^Core/GameEngine/Source/GameClient/GUI/LoadScreen\.cpp$",
        r"^Core/GameEngine/Source/GameClient/MessageStream/(CommandXlat|LookAtXlat|MetaEvent)\.cpp$",
        r"^Core/GameEngine/Source/GameLogic/AI/AIPathfind\.cpp$",
        r"^Core/GameEngine/Source/GameLogic/System/(Damage|GameLogicDispatch)\.cpp$",
        r"^Core/GameEngineDevice/Include/W3DDevice/GameClient/W3DParticleSys\.h$",
        r"^Core/GameEngineDevice/Source/W3DDevice/GameClient/(BaseHeightMap|W3DDisplay|W3DParticleSys|W3DTerrainVisual|W3DTreeBuffer|W3DView)\.cpp$",
        r"^Core/GameEngineDevice/Source/W3DDevice/GameClient/Drawable/Draw/W3D(Debris|Model)Draw\.cpp$",
        r"^Core/GameEngineDevice/Source/W3DDevice/GameClient/GUI/Gadget/W3DPushButton\.cpp$",
        r"^Core/GameEngineDevice/Source/Win32Device/Common/Win32GameEngine\.cpp$",
        r"^Core/Libraries/Source/WWVegas/WW3D2/(CMakeLists\.txt|dx8wrapper\.cpp|pointgr\.(cpp|h)|render2dsentence\.cpp|sortingrenderer\.cpp|texture\.(cpp|h)|textureatlas\.(cpp|h))$",
        r"^Docs/Archipelago/(Manual-Review-And-Debug-Guide|demo-video-context|demo-video-script)\.md$",
        r"^Docs/Archipelago/Operations/(Archipelago-State-Sync-Architecture|Archipelago-Vendor-Sync|Demo-Proof-Review|Player-Release-Architecture)\.md$",
        r"^Docs/Archipelago/Planning/(AP-World-Skeleton-Notes|Archipelago-Implementation-Todo|Archipelago-Logic-Implementation-Guide|Archipelago-Logic-Mapping-Draft|Branch-Integration-Review|Item-Location-Framework|Item-Location-Framework-Branch-Readiness)\.md$",
        r"^GeneralsMD/Code/GameEngine/CMakeLists\.txt$",
        r"^Generals/Code/GameEngine/CMakeLists\.txt$",
        r"^Generals/Code/GameEngine/Include/Common/(CDManager|GlobalData)\.h$",
        r"^Generals/Code/GameEngine/Include/GameClient/CDCheck\.h$",
        r"^Generals/Code/GameEngine/Source/Common/System/CDManager\.cpp$",
        r"^GeneralsMD/Code/GameEngine/Include/GameLogic/(Archipelago(Json|Progress|SlotData|State)|UnlockRegistry)\.h$",
        r"^GeneralsMD/Code/GameEngine/Include/Common/GlobalData\.h$",
        r"^GeneralsMD/Code/GameEngine/Include/GameLogic/UnlockableCheckSpawner\.h$",
        r"^GeneralsMD/Code/GameEngine/Source/Common/(CommandLine|GameEngine)\.cpp$",
        r"^GeneralsMD/Code/GameEngine/Source/Common/GlobalData\.cpp$",
        r"^Generals/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/OptionsMenu\.cpp$",
        r"^GeneralsMD/Code/GameEngine/Source/GameClient/GUI/GUICallbacks/Menus/(ArchipelagoShell|MainMenu|OptionsMenu|ScoreScreen)\.cpp$",
        r"^GeneralsMD/Code/GameEngine/Source/GameLogic/(Archipelago(SlotData|State)|UnlockRegistry)\.cpp$",
        r"^GeneralsMD/Code/GameEngine/Source/GameLogic/Object/Weapon\.cpp$",
        r"^GeneralsMD/Code/GameEngine/Source/GameLogic/System/GameLogic\.cpp$",
        r"^GeneralsMD/Code/GameEngine/Source/GameLogic/UnlockableCheckSpawner\.cpp$",
        r"^GeneralsMD/Code/Main/WinMain\.cpp$",
        r"^scripts/(archipelago_bridge_executable_smoke|archipelago_bridge_local|archipelago_bridge_network_smoke|archipelago_bridge_real_ap_server_smoke|archipelago_extract_ini_config|archipelago_generate_matchup_graph|archipelago_item_location_capacity_report|archipelago_location_catalog_validate|archipelago_logic_contract_validate|archipelago_pr_scope_audit|archipelago_run_checks|archipelago_run_real_ap_smoke|archipelago_runtime_fallback_contract_check|archipelago_seeded_bridge_loop_smoke|archipelago_vendor_capture)\.py$",
        r"^scripts/(build_generalsap_bridge_stub|build_generalsap_bridge|package_generalsap_alpha|run_generalsap_demo_director|run_generalsap_nonhuman_release_checks|run_generalsap_visual_demo_(gate|matrix)|smoke_generalsap_alpha_package|smoke_generalsap_clean_runtime|smoke_generalsap_release_externality|validate_generalsap_alpha_package)\.ps1$",
        r"^scripts/windows_(debug_launch|debug_prepare|demo_run)\.ps1$",
        r"^scripts/requirements-archipelago-smoke\.txt$",
        r"^scripts/tests/test_archipelago_(data_pipeline|generation_smoke_optional|starter_options|world_contract)\.py$",
        r"^scripts/tests/test_qol_options\.py$",
        r"^scripts/test_archipelago_native_progress\.ps1$",
        r"^scripts/test_archipelago_general_sources\.py$",
        r"^scripts/tests/native_progress/ProgressTests\.cpp$",
        r"^scripts/tests/bridge_receipts/(ReceiptTests\.cs|BridgeReceiptTests\.csproj|\.gitignore)$",
        r"^tools/bridge/GeneralsAPBridge/(ApNetworkBridge\.cs|GeneralsAPBridge\.csproj|Program\.cs)$",
        r"^tools/logic-foundry$",
        r"^vendor/archipelago/README\.md$",
        r"^vendor/archipelago/vendor\.json$",
        r"^vendor/archipelago/overlay/worlds/generalszh/.*$",
        r"^vendor/archipelago/upstream/.*$",
    )
]

IMPLEMENTATION_DIFF_PATHS = (
    "Generals",
    "GeneralsMD",
    "tools/bridge",
    "scripts",
    "vendor/archipelago/overlay/worlds/generalszh/constants.py",
    "vendor/archipelago/overlay/worlds/generalszh/content_framework.py",
    "vendor/archipelago/overlay/worlds/generalszh/items.py",
    "vendor/archipelago/overlay/worlds/generalszh/production.py",
    "vendor/archipelago/overlay/worlds/generalszh/rules.py",
    "vendor/archipelago/overlay/worlds/generalszh/location_catalog.py",
    "vendor/archipelago/overlay/worlds/generalszh/locations.py",
    "vendor/archipelago/overlay/worlds/generalszh/slot_data.py",
)
FORBIDDEN_FILE_RE = re.compile(
    r"(^|/)(weakness|weaknesses|hold|win|tracker|difficulty|yaml)(\.|/|-|_)",
    re.IGNORECASE,
)
FORBIDDEN_FILE_EXEMPT_PATTERNS = (
    re.compile(r"^vendor/archipelago/upstream/"),
)
FORBIDDEN_IMPLEMENTATION_RE = re.compile(
    r"compute_player_strength|weakness evaluator|capability evaluator|hold logic|win logic|"
    r"tracker ui|authoring ui|yaml difficulty|difficulty mode",
    re.IGNORECASE,
)
FORBIDDEN_IMPLEMENTATION_ALLOWED_LINE_RE = re.compile(
    r"planning-only until Hold/Win logic consumes economy floors|not Hold/Win logic",
    re.IGNORECASE,
)
FORBIDDEN_IMPLEMENTATION_EXEMPT_FILES = {
    "scripts/archipelago_pr_scope_audit.py",
    "scripts/tests/test_archipelago_data_pipeline.py",
}


def git(args: list[str]) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=REPO,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{completed.stderr.strip()}")
    return completed.stdout


def git_ref_exists(ref: str) -> bool:
    try:
        git(["rev-parse", "--verify", f"{ref}^{{commit}}"])
        return True
    except RuntimeError:
        return False


def ensure_remote_ref_available(ref: str) -> bool:
    if git_ref_exists(ref):
        return False

    if "/" not in ref or ref == "HEAD":
        return False

    remote, branch = ref.split("/", 1)
    if not remote or not branch:
        return False

    git(["fetch", "--no-tags", remote, f"{branch}:refs/remotes/{remote}/{branch}"])
    if not git_ref_exists(ref):
        raise RuntimeError(f"Unable to resolve fetched ref: {ref}")
    return True


def normalize_path(path: str) -> str:
    return path.replace("\\", "/").strip()


def is_allowed_file(path: str) -> bool:
    normalized = normalize_path(path)
    return any(pattern.search(normalized) for pattern in ALLOWED_FILE_PATTERNS)


def is_forbidden_file_exempt(path: str) -> bool:
    normalized = normalize_path(path)
    return any(pattern.search(normalized) for pattern in FORBIDDEN_FILE_EXEMPT_PATTERNS)


def find_forbidden_matches(diff_text: str) -> list[dict[str, str | int]]:
    matches: list[dict[str, str | int]] = []
    current_file = ""
    for line_number, line in enumerate(diff_text.splitlines(), start=1):
        if line.startswith("diff --git "):
            parts = line.split()
            current_file = parts[3][2:] if len(parts) >= 4 and parts[3].startswith("b/") else ""
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        if current_file in FORBIDDEN_IMPLEMENTATION_EXEMPT_FILES:
            continue
        if FORBIDDEN_IMPLEMENTATION_ALLOWED_LINE_RE.search(line):
            continue
        if FORBIDDEN_IMPLEMENTATION_RE.search(line):
            matches.append(
                {
                    "file": current_file,
                    "line": line_number,
                    "text": line[:240],
                }
            )
    return matches


def run_scope_audit(base: str, head: str) -> dict[str, object]:
    base_ref_fetched = ensure_remote_ref_available(base)
    merge_base = git(["merge-base", head, base]).strip()
    changed_files = [
        normalize_path(path)
        for path in git(["diff", "--name-only", f"{base}...{head}"]).splitlines()
        if path.strip()
    ]
    unexpected_files = [path for path in changed_files if not is_allowed_file(path)]
    forbidden_files = [
        path
        for path in changed_files
        if FORBIDDEN_FILE_RE.search(path) and not is_forbidden_file_exempt(path)
    ]

    implementation_diff = git(["diff", f"{base}...{head}", "--", *IMPLEMENTATION_DIFF_PATHS])
    forbidden_matches = find_forbidden_matches(implementation_diff)

    return {
        "base": base,
        "head": head,
        "mergeBase": merge_base,
        "baseRefFetched": base_ref_fetched,
        "changedFileCount": len(changed_files),
        "unexpectedFileCount": len(unexpected_files),
        "unexpectedFiles": unexpected_files,
        "forbiddenFileCount": len(forbidden_files),
        "forbiddenFiles": forbidden_files,
        "forbiddenImplementationMatchCount": len(forbidden_matches),
        "forbiddenImplementationMatches": forbidden_matches,
        "status": "passed" if not unexpected_files and not forbidden_files and not forbidden_matches else "failed",
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/codex/ap-world-skeleton-checkpoint")
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args(argv)

    report = run_scope_audit(base=args.base, head=args.head)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
