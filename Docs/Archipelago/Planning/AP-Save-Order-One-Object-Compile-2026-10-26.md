# Save-Order Caller: One-Object Compile

October 26, 2026. Executed only the exact compile-only operation recorded in
[the narrow clearance](AP-One-Object-Compile-Clearance-2026-10-26.md).
No test suite, retry, combined build, linking, deployment, game, browser or server.
No source/gameplay, settings, security, system files or cleanup policy changed.

## Result

All preflight pins matched: affected source, compiler, compiler telemetry helper,
unchanged Windows PowerShell 5.1, Python, console worker and named local SDK
files. The existing x86 Visual Studio environment selected the exact pinned
compiler. No unexpected `CL`/`_CL_` options were injected. Outputs were new and
isolated; no previous artifact was replaced.

`ArchipelagoState.cpp` compiled once with the recorded Release defines/includes,
compile-only `/c` and `/Y-` (fresh headers). Compiler exit **0**, no warnings or
errors, no output truncation. The output is a 5,273,920-byte x86 COFF object:

```text
build/archipelago/save-order-compile-20261026-a/ArchipelagoState.obj
SHA-256: 38540967f724afca04dd10f0c3268864ef2ee656c2564db31a64daf072fbb303
Source SHA-256: 19fe418c383cd12c35ba0adce93144e1803d8a1b38f004fb1f96910ab38676fe
```

The source/candidate/guard and named frozen-data/evidence pins matched after
compilation. The original executable, old candidate/PCH, used Tank case,
authored data, recorded combat results and playtest were not replaced or used as
outputs. The linked game still does not contain this or the guard correction.

## Worker Outcome Kept Separate

The unchanged 90-second/64-KiB worker recorded native exit 0 but status
**incomplete**: its owned `vctip.exe` remained after the root finished, so normal
worker cleanup terminated that helper. Owned handles closed and the job became
empty. This is compile proof, not a clean-worker qualification pass. No unrelated
process was targeted, cleanup was not weakened and the command was not retried.

Evidence: `build/archipelago/tool-clearance-20261026-a/one-object-worker/`,
`one-object-preflight.json`, the unchanged `one-object-plan.json`, and
`build/archipelago/save-order-compile-20261026-a/compile-result.json`.
`checkpoint.json` records the exact object/source/plan and raw receipt hashes
plus the owned-helper observations. The small checkpoint writer has its own
separate completed/empty-job receipt.

The save-order caller's compilation is no longer pending. A separate combined
candidate build remains outside this operation's scope/resource allowance. Any
future game check still needs a fresh locked private case and explicit foreground
authorization. No live startup, persistence, camp behavior, natural kill or
save/reload acceptance follows from this object compile.
