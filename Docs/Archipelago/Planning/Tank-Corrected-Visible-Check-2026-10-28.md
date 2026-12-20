# Corrected Tank Rendering Check

## Actual Result

Matthew explicitly requested one corrected Tank launch, visible, windowed and
muted. The fresh case is `tank-mission04-31a8b79264d1`, prepared from the pinned
proposal with candidate SHA256
`9c0d32029edaedcd2a15c14d4dd025d2761f892ac1dbacf678ab6c8fa70e7a47`.

The owned game started on October 28 at 21:15:14 America/Chicago as PID 35068.
Matthew's direct observation was **"Visible and muted"**. This establishes visible
rendering and mute acceptance for this launch, not camp balance, camp assistance,
leash return, natural root-check delivery or save/reload acceptance.

The runtime log shows the Air Force versus Tank mission initialized. The existing
one-shot runner owns the exact process and ten-minute limit; no automatic retry
is permitted. Historical failed cases and result records remain intact.

## Admission and Preservation

Before preparation, Furi's recorded owner PID 19024 and game were absent, and its
exclusive reservation had already been released. No foreign reservation was
deleted. The expired and consumed October 26 Tank grant was moved byte-for-byte
to the authority's `settled-tank-496ea106f31f4d81a03778959bc938bd-20261028-a/`
archive. Its consumed marker and original attempt remain unchanged.

The existing preparer verified the corrected candidate, source lock, unchanged
three-camp data, exact minimal Rocket Infantry receipt, private mute settings and
empty starting progress. It created independent runtime/profile copies and passed
preflight. A fresh exact authorization was then issued by the existing helper.
The game was launched through the existing guarded one-shot entry point, not a
direct executable, historical permit or console-worker game bypass.

The camps remain Easy 8 Tank Red Guards, Medium 4 Tank Hunters + 2 Battlemasters,
Hard 4 Emperors + 4 Helixes. Combat settings, authored requirements and IDs remain
unchanged. Only this new private runtime/profile can receive new game output.
Playtest, previous saves, authored exports and old combat evidence are not game
write destinations.

## HD2 Hold and Cleanup

The coordination update prohibiting new game/window/heavy work during Matthew's
HD2 gameplay arrived after this Tank process had started. No additional game,
input sequence, focus operation, retry or test is started under that update.
After Matthew confirmed rendering/mute, a small private progress checkpoint was
retained and the exact owned window received one normal close request without
foreground activation or keyboard input. It did not exit within twenty seconds.

Source review found the WM_CLOSE path appends `MSG_META_DEMO_INSTANT_QUIT`, whose
handler is behind `ALLOW_ALT_F4`. The normal close did not finish within the
twenty-second observation. The OS WM_QUIT handling in `Win32GameEngine.cpp` is
also commented out. No alternate messages, focus changes or forced termination
were attempted. No shutdown source change or candidate rebuild was made.

The game subsequently exited normally at 21:23:00, after 465.422 seconds, with
exit code 0. The original runner records `timedOut: false` and
`descendantsTerminated: false`; its owned job had no surviving descendants and its
exact reservation was released. PID 35068 is absent. No foreign marker was removed.
The normal close's delayed effect versus a manual quit was not established;
do not attribute the eventual exit to either without evidence.

Outputs are under
`build/archipelago/tank-corrected-check-proposal-20261028-a/`:
`requested-launch-20261028-a/` holds admission, preservation and visible-review
records; `fresh-case/player-case/attempt-result.json` is the original runner's
terminal receipt. `terminal-result.json` summarizes that receipt and the final
small private progress files. Both native save and outbound state contain receipt
sequence 0 and no completed camp checks or locations. Five small protected combat,
authored-source and launcher/audio inputs match their earlier hashes. There was
no heavy historical-results/playtest archive scan during the HD2 hold; preservation
also relies on the already verified independent runtime and private write paths.

The accepted new gameplay-facing conclusion is that the corrected Tank launch
renders and is muted. Cleanup is complete. The fuller camp and AP checks remain
pending. No further launch/retry, heavy verification or foreground work is
permitted while the current HD2 gameplay hold applies.
