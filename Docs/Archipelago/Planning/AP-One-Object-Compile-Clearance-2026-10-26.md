# Save-Order Compile: Narrow Clearance

October 26, 2026. Read-only reassessment requested after the offline hold. No
compiler or test suite ran; no game, browser, server, UI, install or system-file
change. This supersedes the blanket tooling hold **only for one pending
compile-only operation**, not for a large combined rebuild or any live check.

## What Was Actually Blocking

The earlier all-clean verifier required every worker receipt to be completed
without forced cleanup. That is its qualification rule, not a blanket AGENTS
prohibition on ordinary targeted compiler execution. AGENTS permits audited
headless/audio-free console jobs with finite time/output and exact owned-job
cleanup. The currently authorized offline source work includes such compilation.

The earlier compiler worker's `vctip.exe` was recorded as a member of that exact
owned job. Its resources were closed and the job became empty after the normal
worker cleanup. Keep that receipt **incomplete**; it does not become a clean
worker pass. It also does not establish a leak into unrelated processes or
automatically forbid another independently bounded compile operation.

## Named Inputs Inspected

Only recorded compiler/host paths, SDK files, compile commands, current affected
source, worker source and previous ownership receipts were inspected. No broad
process scan, compiler probe or system repair was performed.

- `cl.exe`: MSVC toolset directory `14.44.35207`, file version `19.44.35222.0`,
  x86 compiler under `Hostx64/x86`; PE subsystem **Windows Console**.
- Its `vctip.exe`: file version `14.44.35222.0`; also **Windows Console**, not a
  hidden GUI game/application. Its bounded cleanup must still be reported.
- The explicit Windows PowerShell 5.1 executable matches the previously verified
  SHA-256. The console worker also matches its recorded source hash.
- The pending `ArchipelagoState.cpp` matches the tested save-order checkpoint.
  The named local x86 Windows SDK headers/libraries exist and are hashed.
- The unrelated PowerShell 7 files now show a different version/hash, but they
  are not part of this proposed PowerShell-5/direct-compiler command. Their
  change does not need to be repaired or rolled back to compile this object.

The inspected old compiler receipt did not record a separate compiler-binary
hash. Do not claim byte identity with historical compilers. Current exact tool
hashes are now recorded for the next invocation and must be rechecked then.

## Minimal Permitted Operation

Use the existing x86 Visual Studio environment and local SDK through the
unchanged Windows PowerShell 5.1 console host. Select the **one exact Release
entry for `ArchipelagoState.cpp`** from the recorded combined compile database.
Retain its definitions/includes; disable PCH use with `/Y-`; redirect `/Fo` and
`/Fd` to the unused `build/archipelago/save-order-compile-20261026-a/` directory.
Use compile-only `/c`, no link, install, assets, tests, game or server.

Run it once with a 90-second/64-KiB bound under the unchanged owned-job worker.
Reject changed pinned inputs or unexpected injected `CL`/`_CL_` options. Capture
the object/compile result separately from worker lifecycle qualification. If
telemetry again needs owned cleanup, retain that incomplete receipt rather than
weakening cleanup or claiming an all-clean pass. Do not kill unrelated helpers.

Exact proposed command and hashes are saved in
`build/archipelago/tool-clearance-20261026-a/one-object-plan.json`; no compiler
was invoked to prepare it. `assessment.json` and `clearance.json` retain the
ownership and rule reasoning. Their bounded inspection/recording workers have
separate completion receipts.

There is no missing human gameplay decision for this one-object compile. A
large candidate rebuild still needs its existing resource/work boundary met,
and a game launch still needs a new private case and fresh explicit foreground
authorization. This assessment grants neither and proves no live game behavior.
