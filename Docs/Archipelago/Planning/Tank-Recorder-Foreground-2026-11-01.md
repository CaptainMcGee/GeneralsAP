# Tank Recorder Foreground Attempt

## Authorization and Scope

Matthew explicitly requested one visible, windowed, muted launch of the fresh
Tank recorder case, preserving settings, authored logic, results and playtest,
and stopping on problems. The existing launch path was reviewed before use;
no policy or launcher source was relaxed. Static preflight passed. Desktop state
was available, there were no conflicting native applications, and the shared
authority had no active reservation.

The private case was `tank-mission04-ae715fd52df5`, recorder run
`b3a60f6dd7b34e29abc18d199bf49c24`, with candidate SHA-256
`440967bdfde68bc56576090e31235b11eaaea97650d0b3497cd271608d084f4d`.
This consumed the single case. Do not reuse its original `ready.json` as evidence
that it is still unused. The foreground attempt and preserved files are under
`build/archipelago/tank-recorder-package-20261101-a/live-20261101-a`.

## Outcome

Matthew confirmed **visible and silent, $3,000**. The actual mission ran and
exported AP state, but no starting recorder stream appeared. The supervisor
stopped only its owned launcher/game job after approximately 63 seconds and
confirmed no remaining Generals process. The matching single-use authority was
archived and released; no retry occurred. Supply income and save/load were not
tested, and no gameplay qualification was added.

The new diagnostic captured a specific failure rather than an absent record
without context:

```text
Tank opening recorder refused context: initialized=1 loaded=1 foundry=1 slotFailed=0 persistenceBlocked=0 cash=3000 seedMatch=1 slotMatch=1 policyMatch=1 player=FactionAmericaAirForceGeneral mode=0 campaign=challenge_0 challenge=1 mission=mission04 missionMap=GC_TankGeneral saveMap=GC_TankGeneral gameState=1
```

The observer compares the campaign to `CHALLENGE_0` and mission to `Mission04`.
The actual runtime names are lowercase. `AsciiString::operator==(const char*)`
uses `strcmp`, so these context checks reject the running mission. Both actual
map names were valid in this attempt. The prior map/sharing regression fixes do
not resolve this additional mismatch. Do not treat the earlier passing offline
fixtures as proof that their campaign-name representation matches runtime.

## Preservation and Next Step

Before/after private profiles, game logs, exact permit, ownership receipts and
the failed live result are retained. The game rewrote only its private display
options to add Low LOD values and reorder lines; all original option values,
including the five zero-volume values, were retained. No settings were manually
changed, no production source was edited, and playtest was not used.

`live-result.json` records the stopped attempt. `protected-inputs-result.json`
records the final comparison of the 20,733 protected starting files.

The next repair should use the game's campaign/mission name normalization and
add actual lowercase-name regressions for all recorder paths, including the
save snapshot path. It needs a new candidate and unused case before another
separately authorized launch. This task stops without that repair or relaunch.
