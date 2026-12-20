# Console Worker Telemetry Check

October 25, 2026. Authorized scope: mocked recorder tests, followed by exactly
one compile-only observation if they pass. No game, browser, server, graphical
fixture, simulation, product link, installation, asset rebuild or download.
Settings, authored logic, historical results and cleanup rules stay unchanged.

## Source And Test Boundary

The recording change is in the existing authoring worktree's
`scripts/combat_lab_console_worker.py`; its SHA-256 is
`cf6e627e35621ad1a778d6c46faab4b11b09fd3ef8550388504dbcd72ac5a74d`.
This task adds only the focused mocked test source
`scripts/tests/test_console_worker_telemetry.py` there. The recorder itself was
not changed again to obtain a passing run.

The mocks ran through an isolated copy of the pre-instrumentation worker, so
the new recording was not its own bootstrap authority. That preserved source
copy lives only under the new ignored evidence directory. Every process/DLL
function inside the mocked cases is replaced with a Python stub; mock result
files are synthetic, not native qualification or combat evidence.

All **19 tests passed**, including:

- Exact process identity and integer-safe creation/exit FILETIME values.
- Original root handles, exited members, vanished or reused PIDs, denied queries,
  oversized paths and failed parent/status/structure-size observations.
- Observation handle-close failure remaining owned and being handled by the
  unchanged final cleanup path.
- Root success versus retained descendants, root timeout, resume failure,
  unavailable/inconsistent PID lists, bounded snapshots/member details and
  refusal to replace existing evidence directories.
- Actual Windows structure sizes and AST comparison of unchanged admission,
  kernel-binding, command-line and termination code against the old source.

The mocked worker exited zero, with an empty owned job, closed handles and no
forced cleanup. No external test/fixture program was run by those mocked cases.

## The Single Compiler Observation

Used the unchanged `scripts/tests/build_native_score_return.py` in the AP
integration worktree. It takes the existing exact Release ScoreScreen command,
keeps `-c`, removes `/MP` and `/FS`, and redirects object/PDB outputs to a new
directory. It reuses the existing compiler/SDK/PCH; there is no link or PCH build.
The compiler subprocess has its existing 45-second timeout and the worker a
60-second timeout. Existing two-second post-root grace, five-second cleanup,
termination calls and completion classification are unchanged.

The process-local include environment is recorded separately. It uses existing
MSVC 14.44.35207 and the restored local 10.0.22621.0 SDK. Python used `-B` to
avoid bytecode-cache writes. The new result is not an identical-environment
reproduction of old receipts, whose complete environments were not recorded.

Observed result:

- ScoreScreen compilation returned zero without warnings/errors. The original
  source and PCH remain unchanged. Only the new object was written.
- Python root **28612** was identified by its original assigned handle, executable
  path and creation time; it exited zero. Its recorded parent PID was **31636**.
- The first post-root job snapshot reported one active member, **45276**, with
  confirmed owned-job membership, executable
  `C:\Windows\System32\conhost.exe`, and parent PID **28612**.
- That member disappeared during ordinary post-root observation. The final job
  count and PID list were empty. No termination was requested, no timeout or
  stream overflow occurred, and all owned handles closed normally.
- Image-name queries after Python exited returned WinError 31 and were recorded
  as unavailable. Its successful pre-resume image/creation-time observation is
  retained. This query failure is not a compilation error or a game crash.

The compiler worker is **completed**, exit zero, `job_active_zero:true`,
`owners_closed:true`, `forced_termination:false`. This supplies a clean bounded
observation of this compile-only path and exercises real process recording.
It does not identify the survivors in old receipts, prove their cause is fixed,
or qualify a combined game runtime. There was no second compiler attempt.

## Preservation And Next Boundary

Evidence: `build/archipelago/console-telemetry-20261025-a/`. It contains the
starting protection record, frozen bootstrap worker, mock receipts, one compiler
receipt with process observations, process-local environment and separate object.
All earlier receipts remain intact and keep their previous qualification labels.
The final preservation check is recorded separately against the 736 starting
protected paths, including settings/results, old object, PCH, source, compiler,
compile database and the original failed receipts.

Do not repeat unchanged native fixtures or start the full matrix to strengthen
this result. The next useful engineering step is a separately scoped combined
candidate link and offline AP data-path verification. Actual camp spawning,
leashes/assistance, natural rewards, mission return and save/reconnect still need
later fresh foreground authorization. Missing Hold/Win, promotion and real-content
requirements remain missing; this worker check does not grant or complete them.
