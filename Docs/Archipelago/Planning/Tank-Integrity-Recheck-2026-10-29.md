# Tank Input Integrity Recheck

**Later live attempt consumed this case:** save loading still fails inside
snapshot restore, although the app now stays open. See
`Tank-Corrected-Snapshot-Load-Failure-2026-10-29.md`. The unused/preflight status
below is historical; do not reuse its consumed case or grant.

Matthew asked to proceed after the corrected-build launch stopped. This pass
investigated offline; it did not launch a game/GUI or perform another repair.
The already assembled case `tank-mission04-9a80a58b8dd6` remains unused. Do not
duplicate the runtime, re-arm a consumed case, or reinterpret this as live proof.

## Findings

The historical movie, fresh runtime movie and previously repaired playtest texture
currently match their original saved hashes. The differing movie copy remains
read-only and matches the independently observed changed hash. The source movie
returned to its expected hash without this investigation writing or repairing it.
The discrepancy is real retained evidence; its cause is still unknown.

A bounded scan of both projects' Python/PowerShell scripts found archive-copy
references but no match for the named movie or searched bit-flip patterns that
would explain it. A current process snapshot found no Generals or project Python
writer; unrelated MealPrep processes were left alone. These observations cannot
exclude a short-lived or previously exited external writer.

A small recent System-event query surfaced no matching disk/NTFS/storage/WHEA
warnings. This is not a hardware diagnosis or proof of hardware health. No drive
repair, memory stress test, security change, installation, restart or cleanup ran.
The worker's inability to query an already exited process image is a process-
lifecycle observation, not evidence of a failing disk.

## Current Qualification

The two movie files and repaired texture were opened read-only through Windows
handles allowing read-sharing only, blocking ordinary write/delete opens during
the bounded check. Three complete native read/hash rounds matched the original
expected values. While those handles remained open, all original protected pins
and stored previous-case/result inventories matched. The existing fresh case
passed the actual complete preflight, including the corrected candidate/source
lock, private mute settings, minimal receipt and empty unconsumed profile.

All handles closed; the console job finished normally with an empty owned job.
No baseline, failed receipt, old asset, authored data, combat setting, playtest
file or result was overwritten. No new AP receipt was issued. No fresh runtime
copy, launch authorization, native reservation or game attempt was created.

Receipt: `build/archipelago/tank-load-ui-check-20261029-a/requalification.json`
and `requalification-worker/`. Earlier rejected receipts and
`USA_end.differing-preserved.bik` remain alongside them. This supersedes only the
current input-mismatch status, not the unresolved historical cause. Do not claim
the anomaly was explained or fixed by repeated reads.

The corrected runtime is valid on current checks. A later explicit foreground
request and current slot review can use this same unused case, rechecking its
pins before admission. Stop again if a new mismatch occurs. Actual save/load,
promotion display and badge appearance still require Matthew's in-game check.
