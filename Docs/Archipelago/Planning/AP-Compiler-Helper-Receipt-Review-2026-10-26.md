# Compiler Helper: Saved-Receipt Review

October 26, 2026. Narrow review of existing telemetry and directly relevant
worker code only. No compiler rerun, test suite, process scan/query, system or
gameplay edit, process termination, large build, GUI, browser or deployment.

## Exact Observed Helper

The new one-object operation used Windows PowerShell PID **34648** as its owned
root. Root native exit was **0**, observed at **4.625 seconds**. The source
compiler independently recorded exit **0**, produced the pinned x86 object and
emitted no warnings/errors.

The only surviving job member was PID **52252**, recorded parent PID **34476**:

```text
C:\PROGRA~1\MICROS~2\2022\COMMUN~1\VC\Tools\MSVC\1444~1.352\bin\Hostx64\x86\vctip.exe
Canonical toolset: Microsoft Visual Studio 2022 Community / MSVC 14.44.35207
File version: 14.44.35222.0
Pinned SHA-256: cd6f4c474340688531ae5078ec9778c60928dd5a45b2a07b0bc1363bbb42e919
Creation FILETIME: 134374678783296540
```

The same PID **and creation identity** were running, with exact owned-job
membership, at 4.625 and 6.625 seconds. Both accounting snapshots reported one
active process and one matching PID. At 6.625 seconds the worker performed its
existing owned-job cleanup; the final snapshot showed zero active processes and
an empty PID list, and all owned handles closed. It did not hit the 90-second
root timeout. This is not merely a stale accounting count or PID-name guess.

Parent PID 34476 is known, but that parent's image, creation identity and exact
exit were not captured. The operation invoked one compiler and the helper lives
under that compiler toolset, but do not promote this contextual association into
a proven full parent chain. No old PID was reopened to guess at an exited
parent; PIDs may have been reused by now.

## Why The Worker Reports Incomplete

The unchanged worker gives descendants two seconds after root exit, queries
the exact job, and terminates that job if an owned child remains. Forced cleanup
sets `forced_termination` and `descendants_terminated`, so status becomes
`incomplete` even when the root/compiler succeeded. Its final empty-job/closed-
handle conditions are separately recorded. The new receipt matches that source
behavior exactly.

The earlier final guard compile also recorded a live `vctip.exe` after its
bounded component wait, then cleaned it up. Its nonzero root exit came from the
diagnostic helper-wait failure after successful code tests/object compiles. The
new simpler one-object root exits zero and still leaves the helper. Thus this
is not evidence that the guard/save code failed or that the prior diagnostic
wait created the helper's lifetime problem.

## Root-Cause Limit And Acceptance

**Established:** an external compiler-tool helper remains alive after successful
compilation, longer than this worker's existing completion contract permits.
Saved process identity, wait state, PID list, accounting and cleanup agree.
No concrete harness lifecycle defect is demonstrated.

**Not established:** what `vctip.exe` is waiting on internally, its command line,
thread/stack state, telemetry queue/network state, or natural idle/shutdown
duration. Those facts are absent from the saved records. Do not guess that a
longer timeout, environment key, system setting or tool replacement fixes it.

No harness patch or mocked tests were added merely to manufacture a fix. No
cleanup-policy relaxation, global tool/system change, unrelated-process kill or
new compiler experiment was performed. The compiled object's source/hash proof
remains valid; **clean worker qualification remains unpassed**. This does not
undo the separate narrow authority for ordinary bounded console compilation,
and does not qualify a combined game build or authorize another run.

Machine-readable timing and comparison evidence:
`build/archipelago/tool-clearance-20261026-a/helper-lifecycle-assessment.json`.
Original receipts and object remain unchanged. The small receipt-analysis
worker has its own completion/empty-job receipt.
