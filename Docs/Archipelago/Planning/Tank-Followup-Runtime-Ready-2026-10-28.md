# Tank Follow-Up: Private Runtime Ready

**Latest ready case:** `tank-mission04-a1200da4d49c`, prepared after Matthew
authorized the exact texture repair. See `Tank-Fresh-Ready-2026-10-29.md` for
the active unused runtime and current pins. No launch authorization was created.
The blocked/consumed descriptions below are preserved historical checkpoints.

**Fresh preparation blocked:** see `Tank-Fresh-Preparation-Blocked-2026-10-29.md`.
A later read-only check detected a one-byte difference in the protected playtest
`TexturesZH.big`; the preserved private copy still matches the expected hash.
No new case was created and no repair or rebaseline was performed. The earlier
successful preservation receipt below remains historical, not current proof that
the playtest archive matches. No case is currently ready for another launch.

**Current status, October 29:** this case has now been consumed by one explicitly
authorized visible, windowed, muted launch. Matthew confirmed "Visible and
silent" and later reported no gameplay actions. The game exited normally, code
0, after 415.782 seconds; no timeout or descendant termination. The starting
snapshot and final records show no completed camp checks. Camp assistance,
return, natural kill and actual game save/load remain untested. Preserve this
case; do not re-arm it. A new case is needed for the later human-controlled check.
Receipts: `build/archipelago/tank-followup-live-20261029-a/`. Its exact consumed
authority record was archived with a release receipt; the consumed token remains.
The unused/ready descriptions below are the preserved pre-launch checkpoint.

## Post-Restart Offline Recheck

Coordinated resumption was received on October 28, 2026, for offline work only.
The pause checkpoint remains as a historical record, not a launch permission.
Read-only verification after restart found all 1,277 effective protected file
hashes unchanged, matching inventories for the previous visible case (338 files)
and playtest (927 files), and the expected integration branch. The prepared
executable matches the recorded candidate hash. The private profile still has
no native save, attempt receipt, reservation marker or runtime debug log. Its
audio-disable overlay and zero-volume profile settings remain present.

The existing 17-test and actual bridge receipts remain valid for their stated
offline scope; unchanged tests were not repeated. No runtime was rebuilt,
profile regenerated, launch authorization created, or game/GUI started. No
additional offline blocker was identified in this recheck. Remaining acceptance
requires a fresh explicit foreground request and current launch-path/slot review:
camp assistance and leash return, natural root completion, actual game save/load,
and persistence/replay without duplicate rewards. Queue order remains Sky, AP,
then FURI; this document does not reserve a slot or authorize a launch.

## Current State

The private follow-up runtime and unused player profile are assembled offline.
No game, GUI, browser, audio device or AP server was started. No native launch
permission or reservation was created. The native build and combat settings are
unchanged; this is not a new candidate build or gameplay acceptance.

Active case: `tank-mission04-dd930883a31b`.

- Case: `build/archipelago/tank-followup-prep-20261028-b/future-case/`.
- Plan: `future-case/player-case/launch-plan.json`.
- Profile: `future-case/player-case/Profile/UserData/`.
- Candidate SHA256:
  `9c0d32029edaedcd2a15c14d4dd025d2761f892ac1dbacf678ab6c8fa70e7a47`.
- Mission: Air Force versus Tank, `CHALLENGE_0` / `Mission04`.
- Roots: Easy 8, Medium 6, Hard 8; all 22 original IDs/templates/loadouts retained.
- Items: only the existing Shared Rocket Infantry receipt, sequence 0, unconsumed
  in the actual profile. Initial progress, promotions, medals and upgrades remain
  empty. There is no native save yet because the game has not run.
- Visible/windowed arguments and private disabled-audio files are prepared.
- Existing one-shot limits remain one launch, ten minutes and no automatic retry.

The original packet remains unchanged as a record of the earlier planning phase.
Its `runtimePrepared: false` and deferred-preflight fields are historical. Current
assembly/readiness is recorded in the new sidecar reports below, not by rewriting
that packet or either consumed historical case.

## Checks Completed

The existing preparer and read-only preflight verified the corrected package,
source lock, retail load layout, exact proposed slot bytes, new seed/nonce,
minimal player receipt, private audio files and independent copies. The new
case's actual slot and session match the pinned proposal. No prior profile was
reused, and the real profile contains no synthetic native save or completed check.

Before and after preparation, 1,277 protected paths were checked, including all
927 playtest files, all 336 files of the completed rendering case, packet inputs
and relevant helpers. Inventories were checked as well as bytes. The later
evidence-helper correction is recorded explicitly; no other protected path
changed. Existing authored data, combat settings and historical results remain
untouched.

Seventeen focused evidence-checker tests pass. A separate bounded console
rehearsal used the actual matched bridge on small disposable copies:

- Native-format fixture completion `cluster.tank.c02.u03` mapped to location
  `270040203`; it did not assume the killed root must be `u01`.
- A second bridge merge preserved the session, inbound and slot files byte for
  byte, with no extra receipt or check.
- A wrong-seed outbound update was rejected and left those state files unchanged.
- Four read-only snapshot stages compared correctly and still reported
  `gameplayAccepted: false` and `serverAcknowledged: false`.
- The actual prepared profile passed preflight again unchanged, with no attempted
  launch marker or native save. All owned console jobs settled without forced
  termination or remaining processes.

The fixture is explicitly synthetic. It copied native-format documents into a
separate `synthetic-contract/` folder and created a fake kill trace there solely
to exercise the checker. It was never copied into the real profile, exported as
combat evidence or represented as a natural kill or actual game reload.

## Evidence-Checker Correction

The first real-bridge rehearsal caught a false assumption in the new checker:
it required the bridge session's `lastAppliedReceivedItemSequence` to become 0.
Actual `Program.cs` initializes/preserves that placeholder and does not import
the native applied cursor into it. The native save and outbound record own
receipt consumption and must both remain at 0 in this test.

The checker now requires the session placeholder to remain consistent with its
baseline, while retaining the strict native cursor, exact received-item list,
root/location mapping and unchanged permissions checks. The bridge and game were
not modified. A new regression proves that a stable `-1` bridge placeholder with
committed native cursor 0 is valid, while changed receipt metadata is rejected.

The initial failed receipt and exact pre-correction checker bytes are preserved.
Do not replace the old packet's `input-pins.json`: its checker hash describes the
earlier preparation. Use `effective-protected-inputs.json` and the explicit
`evidence-checker-correction.json` alongside the new verification report for the
current checker. The existing native case source locks remain valid.

## Receipts

All current receipts are in
`build/archipelago/tank-followup-prep-20261028-b/assembly-20261028-a/`:

- `runtime-preparation.json`: actual unused runtime/profile assembly.
- `protected-before.json` and `protected-inventories.json`: original input record.
- `offline-verification.json`: bridge/snapshot/preservation outcomes.
- `effective-protected-inputs.json`: explicit current input pins.
- `evidence-checker-correction.json`: narrow tool correction, not native changes.
- `prepare-worker/`, `verify-worker/`, `finish-worker/`, bridge workers and
  `receipt-cursor-regression/`: original bounded process receipts, including the
  first rejected rehearsal.

Preparation composes the existing `archipelago_prepare_tank_slice_check.py`;
there is no alternate launcher or recording service. The actual game was not
invoked by any console worker.

## Still Requires Gameplay

Follow `Tank-Remaining-Check-Preparation-2026-10-28.md` using this unused case.
The remaining observations are Easy camp assistance/return, a natural local-player
root kill, an actual manual game save/load preserving surviving units and stats,
and check persistence without extra rewards. Local bridge mapping does not prove
server acknowledgment. Medium/Hard balance and mission Hold/Win stay outside this
check.

A later fresh explicit foreground request and reviewed current game-test slot
are required. Recheck source/input locks, unused-case status and mute files then;
do not use the prior consumed authorization or bypass any gameplay hold. Nothing
in this offline preparation authorizes a launch.
