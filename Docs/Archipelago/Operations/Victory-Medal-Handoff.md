# AP Victory Medal Handoff

October 25, 2026. Bridge source contract only; no game/server/deployment used.
This does not enable native Boss admission or change any mission rule.

## Field

Local bridge session and `Bridge-Inbound.json` may contain:

```json
{
  "receivedVictoryMedals": ["air_force", "laser", "nuke", "stealth", "superweapon", "tank", "toxin"]
}
```

Values are distinct canonical map keys, ordered consistently. They come from the
seven existing AP medal item names, not mission completions, local challenge
medals, a Boss medal or an inferred goal. No item IDs or existing names changed.
Missing field in an older session means no known medal ownership. Wrong types,
unknown/Boss keys, duplicate keys and case variants are rejected by the bridge
inbound builder, without changing the saved session.

The field is additive bridge metadata, not a seed-data schema/version change.
Existing native `ArchipelagoProgress::parseInbound` ignores extra root fields;
its current receipt stream remains `kind:unlock_group` with original AP sequence
numbers. Medal items are not added as unsupported native receipt kinds.

## Synchronization

The network bridge derives the set only after receiving a synchronized item
history and resolving every received ID through its item-name table. Incomplete
history, receipt gaps or delayed item names preserve the existing saved set.
An authoritative complete history rebuilds the set deterministically; duplicate
medal items do not duplicate ownership. Replay/reconnect do not grant units,
complete missions or send Boss goal status merely because medals are present.
The file bridge copies a validated independent array to inbound.

The bridge's existing stable seed/slot admission still governs session ownership.
The metadata does not relax receipt identity, starting-general, counter or mission
gates. It is not a new money, research, General's Promotion or combat effect.

## Native Connection Follow-Up

The initial bridge-only milestone below did not consume this field natively.
The subsequently authorized source connection is now implemented and checked:
see `Native-Boss-Admission.md`. Native state validates and persists it within
seed/slot admission and the central single-player map-start path requires all
seven medals for Boss. No combined candidate is linked or live-qualified yet.
Medals never mark Boss won; natural victory remains `mission.boss.victory`.

Do not read the file directly from a menu as an alternative authority, convert
medals into ordinary mission wins or enable a boolean Boss shortcut. The correct
consumer required an explicitly approved change to
`GeneralsMD/Code/GameEngine/Source/GameLogic/ArchipelagoState.cpp`, one of the
original 717 protected inputs, and appropriate central mission-entry integration.
That targeted authorization and additive lock update are documented in the
native follow-up; original manifests and receipts remain preserved.

## Verification

The focused `--medal-contracts` managed console entry tests the actual bridge
sources without a network connection. Thirty-six assertions pass for exact medal
mapping, all-seven ownership, delayed names, receipt gaps, replay/reconnect,
duplicate items, unchanged group receipt sequence, no automatic mission/goal,
legacy omission, malformed states and independent inbound copies. Managed build
has zero warnings/errors; build and test jobs exit normally with no forced cleanup.
Existing unrelated goal/caller suites were not rerun. Evidence is under
`build/archipelago/bridge-medals-20261025-a/`.
