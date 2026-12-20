# Private Tank Package Reverified

The existing fresh, unused corrected-build package was verified offline on
October 30 rather than creating another independent runtime copy.

Package: `build/archipelago/tank-restore-package-20261029-a/`.
Case: `tank-mission04-f2f226b2fdd8`.
Candidate SHA256:
`8b4abed38f05f2eca456d4b223a9bea74ec1ceee503a0aeec583f9cd0afbba74`.

The current candidate source lock, package inventory, matched bridge, private
runtime inventory and hashes, independent files, empty player profile, disabled
audio and windowed plan passed their existing validators. All 2,050 protected
paths matched before and after verification. Existing successful preparation
receipts were checked, not rerun or rewritten.

New verification evidence is in
`build/archipelago/tank-restore-reverify-20261030-a/verified.json` and `worker/`.
The bounded audio-free console worker finished with exit zero in 127.579 seconds;
its owned handles closed and job drained without forced termination.

No build, game, GUI, browser, server or audio initialization was performed. No
launch permission was created. Settings, authored content, historical results
and playtest were not changed. Existing launch refusal remains in force.

The package remains ready for a separately authorized foreground check, not
gameplay accepted. Follow its existing `TEST-CARD.md`: save near the starting
base and immediately load that new save before combat. Complete restoration,
camp progress preservation and visual checks still need live acceptance.
