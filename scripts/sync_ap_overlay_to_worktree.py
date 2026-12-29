#!/usr/bin/env python3
"""Check and atomically sync AP world overlay files into the AP worktree.

Compares every ``.py`` and ``.json`` file under
``vendor/archipelago/overlay/worlds/generalszh/`` against
``build/archipelago/archipelago-worktree/worlds/generalszh/`` (ignoring
``__pycache__`` directories).

Usage:
    python scripts/sync_ap_overlay_to_worktree.py --check
    python scripts/sync_ap_overlay_to_worktree.py --apply
    python scripts/sync_ap_overlay_to_worktree.py --apply --prune
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OVERLAY_DIR = REPO_ROOT / "vendor" / "archipelago" / "overlay" / "worlds" / "generalszh"
DEFAULT_WORKTREE_ROOT = REPO_ROOT / "build" / "archipelago" / "archipelago-worktree"
DEFAULT_WORKTREE_DIR = DEFAULT_WORKTREE_ROOT / "worlds" / "generalszh"
TRACKED_SUFFIXES = (".py", ".json")
SYNC_COMMAND_HINT = "python scripts/sync_ap_overlay_to_worktree.py --apply"


@dataclass
class ParityReport:
    overlay_dir: Path
    worktree_dir: Path
    checked_count: int = 0
    missing_in_worktree: list[str] = field(default_factory=list)
    extra_in_worktree: list[str] = field(default_factory=list)
    mismatched: list[tuple[str, str, str]] = field(default_factory=list)  # (rel, overlay_sha, worktree_sha)

    @property
    def is_clean(self) -> bool:
        return not (self.missing_in_worktree or self.extra_in_worktree or self.mismatched)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_tracked_files(root: Path) -> dict[str, Path]:
    """Return relative POSIX paths -> absolute paths for tracked .py/.json files."""
    files: dict[str, Path] = {}
    if not root.is_dir():
        return files
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        base = Path(dirpath)
        for name in sorted(filenames):
            if not name.endswith(TRACKED_SUFFIXES):
                continue
            full_path = base / name
            if not full_path.is_file():
                continue
            rel = full_path.relative_to(root).as_posix()
            files[rel] = full_path
    return files


def compute_parity_report(overlay_dir: Path, worktree_dir: Path) -> ParityReport:
    if not overlay_dir.is_dir():
        raise FileNotFoundError(f"Overlay directory not found: {overlay_dir}")
    if not worktree_dir.is_dir():
        raise FileNotFoundError(f"Worktree directory not found: {worktree_dir}")

    overlay_files = collect_tracked_files(overlay_dir)
    worktree_files = collect_tracked_files(worktree_dir)
    report = ParityReport(
        overlay_dir=overlay_dir,
        worktree_dir=worktree_dir,
        checked_count=len(overlay_files),
    )

    for rel in sorted(overlay_files):
        if rel not in worktree_files:
            report.missing_in_worktree.append(rel)
            continue
        ov_sha = sha256_file(overlay_files[rel])
        wt_sha = sha256_file(worktree_files[rel])
        if ov_sha != wt_sha:
            report.mismatched.append((rel, ov_sha, wt_sha))

    for rel in sorted(worktree_files):
        if rel not in overlay_files:
            report.extra_in_worktree.append(rel)

    return report


def format_parity_report(report: ParityReport) -> str:
    if report.is_clean:
        return (
            f"OK: Overlay/worktree parity verified ({report.checked_count} .py/.json files match) "
            f"[{report.overlay_dir} <-> {report.worktree_dir}]"
        )

    lines = [
        "DRIFT DETECTED: AP overlay and worktree worlds/generalszh are out of sync!",
        f"  Overlay:  {report.overlay_dir}",
        f"  Worktree: {report.worktree_dir}",
    ]
    if report.missing_in_worktree:
        lines.append(f"  Missing in worktree ({len(report.missing_in_worktree)}):")
        for rel in report.missing_in_worktree:
            lines.append(f"    + {rel}")
    if report.extra_in_worktree:
        lines.append(f"  Extra in worktree ({len(report.extra_in_worktree)}):")
        for rel in report.extra_in_worktree:
            lines.append(f"    - {rel}")
    if report.mismatched:
        lines.append(f"  SHA-256 mismatch ({len(report.mismatched)}):")
        for rel, ov_sha, wt_sha in report.mismatched:
            lines.append(f"    ~ {rel} (overlay={ov_sha[:12]}.. worktree={wt_sha[:12]}..)")
    lines.append(f"To sync overlay -> worktree atomically, run: {SYNC_COMMAND_HINT}")
    if report.extra_in_worktree:
        lines.append(f"To also remove extra worktree files, run: {SYNC_COMMAND_HINT} --prune")
    return "\n".join(lines)


def _atomic_copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", suffix=".tmp", dir=str(dst.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out_handle:
            with src.open("rb") as in_handle:
                shutil.copyfileobj(in_handle, out_handle)
            out_handle.flush()
            os.fsync(out_handle.fileno())
        shutil.copystat(src, tmp_path)
        os.replace(tmp_path, dst)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def sync_overlay_to_worktree(
    overlay_dir: Path,
    worktree_dir: Path,
    *,
    prune_extra: bool = False,
) -> tuple[list[str], list[str]]:
    """Atomically copy missing/mismatched .py/.json files from overlay -> worktree."""
    report = compute_parity_report(overlay_dir, worktree_dir)
    copied: list[str] = []
    removed: list[str] = []

    to_copy = sorted({*report.missing_in_worktree, *(rel for rel, _, _ in report.mismatched)})
    for rel in to_copy:
        _atomic_copy_file(overlay_dir / rel, worktree_dir / rel)
        copied.append(rel)

    if prune_extra:
        for rel in sorted(report.extra_in_worktree):
            extra_path = worktree_dir / rel
            if extra_path.is_file():
                extra_path.unlink()
                removed.append(rel)

    return copied, removed


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="Verify parity (read-only) and exit non-zero on drift (default).",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Atomically copy missing/mismatched .py/.json files from overlay to worktree.",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="With --apply, remove extra .py/.json files present only in worktree.",
    )
    parser.add_argument("--overlay", type=Path, default=DEFAULT_OVERLAY_DIR)
    parser.add_argument("--worktree", type=Path, default=DEFAULT_WORKTREE_DIR)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.prune and not args.apply:
        print("ERROR: --prune requires --apply.", file=sys.stderr)
        return 2

    if not args.overlay.is_dir():
        print(f"ERROR: Overlay directory not found: {args.overlay}", file=sys.stderr)
        return 2
    if not args.worktree.is_dir():
        print(f"ERROR: Worktree directory not found: {args.worktree}", file=sys.stderr)
        return 2

    if args.apply:
        copied, removed = sync_overlay_to_worktree(
            args.overlay,
            args.worktree,
            prune_extra=args.prune,
        )
        print(f"Synced overlay -> worktree: copied={len(copied)} removed={len(removed)}")
        for rel in copied:
            print(f"  COPY {rel}")
        for rel in removed:
            print(f"  PRUNE {rel}")
        after = compute_parity_report(args.overlay, args.worktree)
        print(format_parity_report(after))
        return 0 if after.is_clean else 1

    report = compute_parity_report(args.overlay, args.worktree)
    print(format_parity_report(report))
    return 0 if report.is_clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
