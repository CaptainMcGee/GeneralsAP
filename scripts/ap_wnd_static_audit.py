#!/usr/bin/env python3
"""Headless static structural audit for custom Archipelago .wnd UI screens.

Checks all 5 custom screens under Data/Archipelago/UI/Wnd/:
  - ArchipelagoHub.wnd
  - APConnect.wnd
  - APCheckTracker.wnd
  - APMissionIntel.wnd
  - APLogicMapOverlay.wnd

Audits:
  1. Valid control IDs (<File.wnd>:<ControlName>), zero duplicate IDs, required controls present,
     and cross-references against C++ control lookups in ArchipelagoShell.cpp / APLogicMapView.cpp.
  2. Valid non-zero, in-bounds SCREENRECTs and parent-child containment.
  3. Pairwise overlap detection among visible interactive widgets (separating intentional map
     marker overlays from unintended overlaps).
  4. Missing CSF / ap_shell_strings.json text keys.
  5. Conservative text-width overflow estimation and runtime-dynamic widget inventory, producing
     an exact checklist of spots needing Phase 2 visual inspection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from archipelago_build_localized_name_map import DEFAULT_CSF, load_csf_strings  # noqa: E402
from wnd_workbench import (  # noqa: E402
    DEFAULT_AP_STRINGS,
    DEFAULT_AP_WND_ROOT,
    DEFAULT_REQUIRED_CONTROLS,
    flatten_windows,
    load_required_controls,
    parse_wnd_text,
    strip_quotes,
)

TARGET_WNDS: tuple[str, ...] = (
    "ArchipelagoHub.wnd",
    "APConnect.wnd",
    "APCheckTracker.wnd",
    "APMissionIntel.wnd",
    "APLogicMapOverlay.wnd",
)

INTERACTIVE_TYPES: frozenset[str] = frozenset(
    {
        "PUSHBUTTON",
        "TEXTENTRY",
        "COMBOBOX",
        "LISTBOX",
        "CHECKBOX",
        "RADIOBUTTON",
        "HORIZONTALSLIDER",
        "VERTICALSLIDER",
        "TABCONTROL",
    }
)

# C++ sources that look up controls on the 5 custom Archipelago .wnd files.
CPP_UI_SOURCES: tuple[Path, ...] = (
    REPO_ROOT / "GeneralsMD" / "Code" / "GameEngine" / "Source" / "GameClient" / "GUI" / "GUICallbacks" / "Menus" / "ArchipelagoShell.cpp",
    REPO_ROOT / "GeneralsMD" / "Code" / "GameEngine" / "Source" / "GameClient" / "GUI" / "GUICallbacks" / "Menus" / "APLogicMapView.cpp",
)

# Known legacy / optional C++ lookups intentionally removed or only conditionally bound.
KNOWN_OPTIONAL_OR_LEGACY_CPP_REFS: dict[str, str] = {
    "APMissionIntel.wnd:ComboMissionSelect": "Legacy selector intentionally replaced by map-first WinMapPreview + markers (see test_mission_intel_uses_map_first_controls).",
}

# Controls whose final text/content is populated dynamically at runtime and should be checked visually in Phase 2.
DYNAMIC_VISUAL_CONTROLS: dict[str, str] = {
    "ArchipelagoHub.wnd:LabelConnectionState": "Live bridge connection state text",
    "ArchipelagoHub.wnd:LabelCompletedChecksValue": "Dynamic completed check counter",
    "ArchipelagoHub.wnd:LabelPendingChecksValue": "Dynamic remaining check counter",
    "ArchipelagoHub.wnd:LabelPlayerValue": "Slot name length varies per AP session",
    "ArchipelagoHub.wnd:LabelFooterHint": "Two-line bridge note wraps inside the SESSION card",
    "ArchipelagoHub.wnd:LabelProgress": "Dynamic 'N of M checks sent (P%)' progress caption",
    "ArchipelagoHub.wnd:ProgressFill": "Progress bar fill width set from sent/total at runtime",
    "APConnect.wnd:LabelSeedValue": "Seed ID length varies per AP session",
    "APConnect.wnd:LabelConfirmedValue": "Dynamic server-confirmed check count",
    "APConnect.wnd:LabelSavedValue": "Dynamic locally saved check count",
    "APConnect.wnd:LabelStatus": "Live connection status / error text",
    "APConnect.wnd:LabelPlayer": "Dynamic host/slot summary text",
    "APMissionIntel.wnd:WinMapPreview": "Custom TGA map preview + runtime vector overlay",
    "APMissionIntel.wnd:LabelMissionName": "Selected mission title populated at runtime",
    "APMissionIntel.wnd:LabelMissionState": "Mission status badge text populated at runtime",
    "APMissionIntel.wnd:LabelHoldState": "Hold readiness badge text",
    "APMissionIntel.wnd:LabelHoldMissing": "Variable-length missing items list for Hold",
    "APMissionIntel.wnd:LabelWinState": "Win readiness badge text",
    "APMissionIntel.wnd:LabelWinMissing": "Variable-length missing items list for Win",
    "APMissionIntel.wnd:LabelClusterName": "Hovered/selected cluster label",
    "APMissionIntel.wnd:LabelClusterState": "Cluster state color/text",
    "APMissionIntel.wnd:LabelMissingTypes": "Variable-length weakness requirements list",
    "APCheckTracker.wnd:LabelSummary": "Dynamic summary line populated at runtime",
    "APCheckTracker.wnd:LabelCompletedValue": "Dynamic completed count",
    "APCheckTracker.wnd:LabelPendingValue": "Dynamic pending count",
    "APCheckTracker.wnd:ListChecks": "Scrollable multi-column check ledger populated at runtime",
    "APLogicMapOverlay.wnd:APLogicMapOverlayParent": "Canvas/tooltips/What-If sidebar rendered dynamically by APLogicMapView.cpp",
}

_RECT_RE = re.compile(
    r"UPPERLEFT:\s*(-?\d+)\s+(-?\d+)\s*,\s*BOTTOMRIGHT:\s*(-?\d+)\s+(-?\d+)\s*,\s*CREATIONRESOLUTION:\s*(-?\d+)\s+(-?\d+)",
    re.IGNORECASE | re.DOTALL,
)
_FONT_RE = re.compile(
    r'NAME:\s*"([^"]+)"\s*,\s*SIZE:\s*(\d+)\s*,\s*BOLD:\s*(\d+)',
    re.IGNORECASE,
)
_CPP_WND_REF_RE = re.compile(
    r'"((?:ArchipelagoHub|APConnect|APCheckTracker|APMissionIntel|APLogicMapOverlay)\.wnd:([A-Za-z0-9_%]+))"'
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_rect(raw: str) -> dict[str, int] | None:
    m = _RECT_RE.search(raw or "")
    if not m:
        return None
    x1, y1, x2, y2, rw, rh = (int(v) for v in m.groups())
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "resW": rw, "resH": rh, "w": x2 - x1, "h": y2 - y1}


def _parse_font(raw: str) -> tuple[str, int, bool]:
    m = _FONT_RE.search(raw or "")
    if not m:
        return ("Arial", 12, False)
    return (m.group(1), int(m.group(2)), m.group(3) != "0")


def _rects_overlap(a: dict[str, int], b: dict[str, int]) -> tuple[bool, int, int]:
    ox = min(a["x2"], b["x2"]) - max(a["x1"], b["x1"])
    oy = min(a["y2"], b["y2"]) - max(a["y1"], b["y1"])
    if ox > 0 and oy > 0:
        return (True, ox, oy)
    return (False, 0, 0)


def _load_text_tables(
    strings_json_path: Path = DEFAULT_AP_STRINGS,
    csf_path: Path = DEFAULT_CSF,
) -> tuple[dict[str, str], dict[str, str]]:
    ap_strings: dict[str, str] = {}
    if strings_json_path.is_file():
        raw = json.loads(strings_json_path.read_text(encoding="utf-8"))
        ap_strings = {str(k): str(v) for k, v in raw.items()}

    csf_strings: dict[str, str] = {}
    if csf_path.is_file():
        csf_raw = load_csf_strings(csf_path)
        csf_strings = {str(k): str(v) for k, v in csf_raw.items()}
    return ap_strings, csf_strings


def _lookup_text(raw_key: str, ap_strings: dict[str, str], csf_strings: dict[str, str]) -> tuple[str | None, str]:
    if not raw_key:
        return ("", "empty")
    if ":" not in raw_key:
        return (raw_key, "literal")
    if raw_key in ap_strings:
        return (ap_strings[raw_key], "ap_shell_strings")
    if raw_key in csf_strings:
        return (csf_strings[raw_key], "generals_csf")
    lower = raw_key.lower()
    for table_name, table in (("ap_shell_strings", ap_strings), ("generals_csf", csf_strings)):
        for k, v in table.items():
            if k.lower() == lower:
                return (v, f"{table_name}_casefold")
    return (None, "missing")


def _extract_cpp_refs(cpp_paths: tuple[Path, ...] = CPP_UI_SOURCES) -> dict[str, list[str]]:
    refs: dict[str, list[str]] = {}
    for p in cpp_paths:
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for m in _CPP_WND_REF_RE.finditer(text):
            full_id = m.group(1)
            if "%" in full_id:
                continue  # printf format pattern handled separately
            refs.setdefault(full_id, []).append(p.name)
    return refs


def _build_node_lookup(roots: list[Any]) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Flatten parsed WND windows while preserving full ancestor chains."""
    records: list[dict[str, Any]] = []
    ancestors_by_name: dict[str, list[str]] = {}

    def walk(node: Any, chain: list[str]) -> None:
        name = node.get_name()
        props = {k: v for k, v in node.properties}
        rec = {
            "name": name,
            "parent_name": chain[-1] if chain else None,
            "ancestors": list(chain),
            "window_type": strip_quotes(props.get("WINDOWTYPE", "")).upper(),
            "status": props.get("STATUS", "").upper(),
            "style": props.get("STYLE", "").upper(),
            "screenrect_raw": props.get("SCREENRECT", ""),
            "font_raw": props.get("FONT", ""),
            "text_raw": strip_quotes(props.get("TEXT", "")),
            "rect": _parse_rect(props.get("SCREENRECT", "")),
        }
        records.append(rec)
        ancestors_by_name[name] = list(chain)
        for child in node.children:
            walk(child, [*chain, name])

    for root in roots:
        walk(root, [])
    return records, ancestors_by_name


def audit_single_wnd_text(
    *,
    wnd_name: str,
    text: str,
    required_controls: set[str],
    ap_strings: dict[str, str],
    csf_strings: dict[str, str],
    cpp_refs: dict[str, list[str]] | None = None,
    file_sha256: str = "",
) -> dict[str, Any]:
    parsed = parse_wnd_text(text)
    records, _ = _build_node_lookup(parsed["windows"])
    rect_by_name: dict[str, dict[str, int]] = {}
    name_counts: dict[str, int] = {}

    hard_failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    visual_checks: list[dict[str, Any]] = []

    if not records:
        hard_failures.append({"kind": "empty_wnd", "control": wnd_name, "detail": "No WINDOW nodes parsed"})

    for rec in records:
        name = rec["name"]
        if not name or not name.startswith(f"{wnd_name}:") or len(name.split(":", 1)[1].strip()) == 0:
            hard_failures.append({"kind": "invalid_control_id", "control": name or "<unnamed>", "detail": f"Expected '{wnd_name}:<ControlName>'"})
        name_counts[name] = name_counts.get(name, 0) + 1

        rect = rec["rect"]
        if rect is None:
            hard_failures.append({"kind": "missing_screenrect", "control": name, "detail": "SCREENRECT missing or unparseable"})
        else:
            rect_by_name[name] = rect
            if rect["w"] <= 0 or rect["h"] <= 0:
                hard_failures.append({"kind": "zero_or_negative_rect", "control": name, "rect": rect, "detail": f"Non-positive size {rect['w']}x{rect['h']}"})
            if rect["resW"] <= 0 or rect["resH"] <= 0:
                hard_failures.append({"kind": "invalid_resolution", "control": name, "rect": rect, "detail": f"Invalid CREATIONRESOLUTION {rect['resW']}x{rect['resH']}"})
            elif rect["x1"] < 0 or rect["y1"] < 0 or rect["x2"] > rect["resW"] or rect["y2"] > rect["resH"]:
                hard_failures.append(
                    {
                        "kind": "out_of_bounds_rect",
                        "control": name,
                        "rect": rect,
                        "detail": f"Rect ({rect['x1']},{rect['y1']})-({rect['x2']},{rect['y2']}) outside {rect['resW']}x{rect['resH']}",
                    }
                )
            parent_name = rec["parent_name"]
            if parent_name and parent_name in rect_by_name:
                pr = rect_by_name[parent_name]
                if rect["x1"] < pr["x1"] or rect["y1"] < pr["y1"] or rect["x2"] > pr["x2"] or rect["y2"] > pr["y2"]:
                    # Allow tiny border tolerance? No, report exact coords as warning or visual check.
                    warnings.append(
                        {
                            "kind": "child_outside_parent_rect",
                            "control": name,
                            "parent": parent_name,
                            "rect": rect,
                            "parentRect": pr,
                            "detail": f"Child extends beyond parent {parent_name}",
                        }
                    )
                    visual_checks.append(
                        {
                            "screen": wnd_name,
                            "control": name,
                            "reason": "child_outside_parent_rect",
                            "detail": f"Inspect clipping/alignment vs parent {parent_name} ({rect['x1']},{rect['y1']})-({rect['x2']},{rect['y2']} vs {pr['x1']},{pr['y1']})-({pr['x2']},{pr['y2']})",
                        }
                    )

        # CSF / string key check + conservative text width overflow check.
        raw_text = rec["text_raw"]
        if raw_text:
            resolved, source = _lookup_text(raw_text, ap_strings, csf_strings)
            if resolved is None:
                hard_failures.append({"kind": "missing_string_key", "control": name, "textKey": raw_text, "detail": f"Key '{raw_text}' missing from ap_shell_strings.json and generals.csf"})
            elif rect is not None and rect["w"] > 0:
                font_name, font_size, bold = _parse_font(rec["font_raw"])
                char_w = font_size * (0.62 if bold else 0.56)
                pad_x = 16 if rec["window_type"] == "PUSHBUTTON" else 8
                est_w = len(resolved) * char_w + pad_x
                multiline_ok = ("WORDWRAP" in rec["style"]) and (rect["h"] >= font_size * 2.2)
                if est_w > rect["w"] and not multiline_ok:
                    warnings.append(
                        {
                            "kind": "text_width_overflow_risk",
                            "control": name,
                            "textKey": raw_text,
                            "resolvedText": resolved,
                            "source": source,
                            "font": f"{font_name} {font_size}{'B' if bold else ''}",
                            "estimatedWidthPx": round(est_w, 1),
                            "controlWidthPx": rect["w"],
                            "controlHeightPx": rect["h"],
                        }
                    )
                    visual_checks.append(
                        {
                            "screen": wnd_name,
                            "control": name,
                            "reason": "text_width_overflow_risk",
                            "detail": f"Text '{resolved}' ({font_name} {font_size}) est {est_w:.0f}px vs rect {rect['w']}x{rect['h']}px",
                        }
                    )
                elif est_w > rect["w"] * 0.90 and not multiline_ok and len(resolved) >= 8:
                    visual_checks.append(
                        {
                            "screen": wnd_name,
                            "control": name,
                            "reason": "tight_text_fit",
                            "detail": f"Text '{resolved}' ({font_name} {font_size}) est {est_w:.0f}px vs rect {rect['w']}px (>=90% width)",
                        }
                    )

        # Register known runtime-dynamic widgets for Phase 2 visual inspection.
        if name in DYNAMIC_VISUAL_CONTROLS:
            visual_checks.append(
                {
                    "screen": wnd_name,
                    "control": name,
                    "reason": "dynamic_runtime_content",
                    "detail": DYNAMIC_VISUAL_CONTROLS[name],
                }
            )

    duplicates = sorted(k for k, c in name_counts.items() if c > 1)
    for dup in duplicates:
        hard_failures.append({"kind": "duplicate_control_id", "control": dup, "count": name_counts[dup], "detail": f"Control ID appears {name_counts[dup]} times"})

    present_names = set(name_counts.keys())
    missing_req = sorted(required_controls - present_names)
    for req in missing_req:
        hard_failures.append({"kind": "missing_required_control", "control": req, "detail": "Listed in ap_shell_required_controls.json but absent from WND"})

    # Check overlapping visible interactive widgets (skip ancestor/descendant pairs).
    interactive = [
        rec
        for rec in records
        if rec["window_type"] in INTERACTIVE_TYPES and "HIDDEN" not in rec["status"] and rec["rect"] is not None
    ]
    for i in range(len(interactive)):
        a = interactive[i]
        for j in range(i + 1, len(interactive)):
            b = interactive[j]
            if a["name"] in b["ancestors"] or b["name"] in a["ancestors"]:
                continue
            ov, ox, oy = _rects_overlap(a["rect"], b["rect"])
            if ov:
                hard_failures.append(
                    {
                        "kind": "overlapping_interactive_widgets",
                        "control": a["name"],
                        "otherControl": b["name"],
                        "overlapPx": [ox, oy],
                        "rectA": a["rect"],
                        "rectB": b["rect"],
                        "detail": f"{a['name']} overlaps {b['name']} by {ox}x{oy}px",
                    }
                )

    # Cross-check C++ static control references for this screen.
    cpp_missing_known: list[dict[str, Any]] = []
    if cpp_refs:
        prefix = f"{wnd_name}:"
        for ref_id, files in sorted(cpp_refs.items()):
            if not ref_id.startswith(prefix):
                continue
            if ref_id not in present_names:
                if ref_id in KNOWN_OPTIONAL_OR_LEGACY_CPP_REFS:
                    cpp_missing_known.append({"control": ref_id, "files": sorted(set(files)), "note": KNOWN_OPTIONAL_OR_LEGACY_CPP_REFS[ref_id]})
                else:
                    warnings.append(
                        {
                            "kind": "cpp_ref_not_in_wnd",
                            "control": ref_id,
                            "files": sorted(set(files)),
                            "detail": "Referenced in C++ shell source but absent from WND",
                        }
                    )
                    visual_checks.append(
                        {
                            "screen": wnd_name,
                            "control": ref_id,
                            "reason": "cpp_ref_not_in_wnd",
                            "detail": f"Referenced in {', '.join(sorted(set(files)))} but missing from {wnd_name}",
                        }
                    )

    # Flag cluster marker buttons for Phase 2 visual alignment check on APMissionIntel.wnd.
    if wnd_name == "APMissionIntel.wnd":
        markers = [r["name"] for r in records if "ButtonClusterMarker" in r["name"]]
        if len(markers) < 9:
            hard_failures.append(
                {
                    "kind": "insufficient_cluster_markers",
                    "control": f"{wnd_name}:ButtonClusterMarker",
                    "detail": f"Expected >=9 cluster markers for 6-9 camp layouts, found {len(markers)}",
                }
            )
        if markers:
            visual_checks.append(
                {
                    "screen": wnd_name,
                    "control": f"{wnd_name}:ButtonClusterMarker01..{len(markers):02d}",
                    "reason": "runtime_marker_positioning",
                    "detail": f"{len(markers)} cluster marker buttons repositioned dynamically over WinMapPreview at runtime",
                }
            )

    return {
        "wndFile": wnd_name,
        "sha256": file_sha256,
        "controlCount": len(records),
        "interactiveCount": len(interactive),
        "passedStatic": len(hard_failures) == 0,
        "hardFailures": hard_failures,
        "warnings": warnings,
        "knownOptionalCppRefs": cpp_missing_known,
        "phase2VisualChecks": visual_checks,
    }


def run_wnd_static_audit(
    wnd_root: Path = DEFAULT_AP_WND_ROOT,
    required_path: Path = DEFAULT_REQUIRED_CONTROLS,
    strings_path: Path = DEFAULT_AP_STRINGS,
    csf_path: Path = DEFAULT_CSF,
    cpp_paths: tuple[Path, ...] = CPP_UI_SOURCES,
    wnd_names: tuple[str, ...] = TARGET_WNDS,
) -> dict[str, Any]:
    required_map = load_required_controls(required_path)
    ap_strings, csf_strings = _load_text_tables(strings_path, csf_path)
    cpp_refs = _extract_cpp_refs(cpp_paths)

    screens: list[dict[str, Any]] = []
    all_visual_checks: list[dict[str, Any]] = []
    total_hard_failures = 0
    total_warnings = 0

    for wnd_name in wnd_names:
        wnd_path = wnd_root / wnd_name
        if not wnd_path.is_file():
            screens.append(
                {
                    "wndFile": wnd_name,
                    "sha256": "",
                    "controlCount": 0,
                    "interactiveCount": 0,
                    "passedStatic": False,
                    "hardFailures": [{"kind": "missing_file", "control": wnd_name, "detail": f"File not found: {wnd_path}"}],
                    "warnings": [],
                    "knownOptionalCppRefs": [],
                    "phase2VisualChecks": [],
                }
            )
            total_hard_failures += 1
            continue
        text = wnd_path.read_text(encoding="latin-1")
        entry = audit_single_wnd_text(
            wnd_name=wnd_name,
            text=text,
            required_controls=required_map.get(wnd_name, set()),
            ap_strings=ap_strings,
            csf_strings=csf_strings,
            cpp_refs=cpp_refs,
            file_sha256=_sha256_file(wnd_path),
        )
        screens.append(entry)
        total_hard_failures += len(entry["hardFailures"])
        total_warnings += len(entry["warnings"])
        all_visual_checks.extend(entry["phase2VisualChecks"])

    return {
        "schemaVersion": 1,
        "kind": "ap_wnd_static_audit",
        "passedStatic": total_hard_failures == 0,
        "screenCount": len(screens),
        "hardFailureCount": total_hard_failures,
        "warningCount": total_warnings,
        "phase2VisualCheckCount": len(all_visual_checks),
        "csfLoadedCount": len(csf_strings),
        "apShellStringsCount": len(ap_strings),
        "screens": screens,
        "phase2VisualChecklist": all_visual_checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static structural audit of custom Archipelago .wnd UI screens")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    result = run_wnd_static_audit()
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    status = "PASS (static)" if result["passedStatic"] else "FAIL (static)"
    print(
        f"[WND-AUDIT] {status} | screens={result['screenCount']} | hardFailures={result['hardFailureCount']} "
        f"| warnings={result['warningCount']} | phase2VisualChecks={result['phase2VisualCheckCount']}"
    )
    for screen in result["screens"]:
        s_tag = "PASS" if screen["passedStatic"] else "FAIL"
        print(
            f"  - {screen['wndFile']}: {s_tag} | controls={screen['controlCount']} "
            f"| interactive={screen['interactiveCount']} | failures={len(screen['hardFailures'])} "
            f"| warnings={len(screen['warnings'])} | visualChecklist={len(screen['phase2VisualChecks'])}"
        )
        for fail in screen["hardFailures"]:
            print(f"      FAIL [{fail['kind']}] {fail['control']}: {fail['detail']}")
    return 0 if result["passedStatic"] else 1


if __name__ == "__main__":
    sys.exit(main())
