# Tank Direct-Map Black Screen

## Failed Attempt

The visible/windowed/muted `case-v2` attempt was stopped after Matthew reported
a black screen. Audio was confirmed muted. Preserve the consumed one-shot case:
`build/archipelago/tank-slice-case-prep-20261026-a/case-v2/`.
No retry or replacement of that case is part of this correction.

Its native log records successful NVIDIA D3D device creation at 800x600,
Challenge setup for Air Force versus Tank, camp registration and continuing
simulation frames through frame 4300. The native AP save consumed Rocket
Infantry but recorded no camp checks. This is not proof of visible rendering or
successful gameplay. One `Begin_Render` failure is logged; that line alone
cannot distinguish a movie gate from a device/focus failure.

## Source Cause and Narrow Correction

The implementation branch did not include the accepted direct-map display fix
from the preserved authoring branch. Compare `GameEngine.cpp` on both branches
and the authoring simulation plan's "Visible launch note" (around line 6863).

In the failed source, selecting a direct map disables intro playback but two
later initialization paths unconditionally set `m_afterIntro = TRUE`. The next
`GameClient::update` can enter the shell/movie transition and set
`m_breakTheMovie = TRUE`. `Shell::showShell` refuses to open the menu for an
initial-file launch, while `W3DDisplay::draw` refuses scene drawing while that
movie flag is set. This supplies a concrete path to a running but black mission;
it does not require a missing texture, changed combat setting or broken GPU.

The correction mechanically transfers the established startup changes only:

- Clear `m_afterIntro` and `m_breakTheMovie` alongside direct-map intro suppression.
- Hide the shell safely when bypassing its normal menu callbacks.
- Restrict both later shell-transition assignments to ordinary menu startup,
  excluding direct maps and replay startup.

The existing `-file` / `-apSmokeChallenge` arguments, campaign/general selection,
single-player mode, normal Challenge difficulty/rank, AP receipts, audio settings,
renderer options and all combat behavior remain unchanged. No lab skirmish path,
no-shroud switch, renderer wrapper or driver/system change was introduced.

## Offline Checks

Outputs: `build/archipelago/black-screen-offline-20261026-a/`.

`protect-worker` saved hashes for 25,260 existing files plus the exact dirty
`GameEngine.cpp` bytes before edits. The consumed case and its logs/results are
included. `checks-v2` compiles the actual direct-map branch and both later guard
statements into an audio-free/window-free console harness with inert surrounding
services. The old source fails the drawable-state assertion; the corrected
source passes 23 assertions covering direct maps, Challenge argument preservation,
missing shell, menu quickstart, ordinary intro and replay exclusion. Three Python
checks verify extraction and the intended source boundaries. No game renderer or
game loop executes in these tests.

The initial harness compile receipt is retained in `before-compile`: its local
include path was one directory too high. The corrected harness uses the verified
private compiler and SDK without changing installed tools or settings.

The separate candidate build uses the existing audited offline build helper,
private compiler, local dependencies and bounded owned-console workers. No install
target or game executable is invoked. The corrected native candidate and matched
production bridge linked successfully in `candidate/`. Executable SHA256:
`9c0d32029edaedcd2a15c14d4dd025d2761f892ac1dbacf678ab6c8fa70e7a47`.
The candidate's current source lock was checked after both builds. Five existing
fresh-profile tests and one mocked foreground-permission test also pass; their
fake permission files stay in disposable test directories, not live authority.
The final preservation report is recorded beside the checks. Historical candidate/package source locks are
not regenerated: they correctly refer to the older source, and must not be
presented as qualifying the corrected source.

The initial monolithic preservation scan reached its 180-second limit while the
candidate was building; its incomplete receipt remains in `preservation-worker`.
The final scan instead divides the same baseline into 16 size-balanced parts,
each with its own 90-second console limit and retained result. No timeout receipt
is relabeled as passing and no protected file is skipped to shorten the scan.
All 16 parts completed cleanly. The final report verifies 25,260 baseline files;
only the declared startup source and earlier-check document changed. The failed
case's 336 files and playtest's 927 files retain identical inventories and bytes.
`delivery.json` records the final source-lock, candidate and worker verification.

## Acceptance Boundary

This fixes a source-backed startup defect and tests its decisions offline. It
does not establish that the corrected candidate visibly renders on this desktop.
Do not mark the Tank camp or mission accepted. A later explicitly authorized
foreground check must use a new reviewed case, keep muted/windowed mode, and stop
on black output or other problems. No GUI, game, browser, server or simulation is
launched during this investigation.
