# Approved Camp and Cash Values

Matthew approved these values on October 30, 2026. No game or GUI was launched.

## Camp Settings

For the existing average/test (`gameDifficulty.medium`) configuration:

| Camp | HP | Damage | Fixed Starting Rank |
| --- | --- | --- | --- |
| Easy | 2.0x | 0.8x | Veteran |
| Medium | 3.5x | 1.5x | Elite |
| Hard | 5.0x, unchanged | 2.0x, unchanged | Heroic |

The other YAML difficulty presets, camp counts, army budgets, protections,
unit-specific modifiers, upgrades and authored weaknesses are unchanged.

The authoring branch's canonical `cluster_tier_scaling.json` and three source
fallback INIs are updated, not installed playtest files. The integration branch's
current combat-profile contract carries the same settings and new scaling-file
hash. Its profile hash is
`58f79b0ba61b48175011330445748c1ddb97ed55b457971d80d9e0cef2c14712`.
The previous profile was
`b1ec961f9ddf50a25a1bb44952161b4676877cc47c5dd4cfe69c5bdd7aa10e7a`.
Do not relabel old fights as evidence for the new values. No existing result,
ledger, authored export, prepared runtime or candidate manifest was rewritten.

Registered camp setup already assigns the starting rank and calls
`setTrainable(FALSE)` for roots and appropriate children. The XP gain path
checks trainability before increasing XP; current save serialization preserves
that flag. Removal from camp ownership restores native template trainability.
These are offline source checks, not a new runtime acceptance claim. No new
veterancy or rank bonuses were introduced.

## Supply Cache

The existing AP catalog now defines **$1,000 per item**, with no progression
scaling. It remains one-time cash filler, distinct from the permanent $2,000
Starting Money item and production upgrades. The established intended behavior
is immediate cash during a mission, otherwise queued for the next mission.

**Native cash delivery remains unimplemented.** `runtime_field` remains `None`;
the catalog does not advertise a functioning grant. The amount decision is now
resolved, but it must not be mistaken for connected cash delivery. The next
cash slice needs a separate receipt/queued-cash/save-load implementation with
duplicate, interrupted-write, menu, wrong-seed and rollback tests. Never implement
this as a starting-money floor, a replayable bridge count or a weakness answer.

## Preservation and Offline Checks

Exact pre-edit dirty files are in
`build/archipelago/ap-camp-economy-revision-20261030-a/before/`.
Twenty focused AP tests passed, including new value/hash/cash-contract checks and
existing camp setup/content tests. The authoring runtime-scaling check passed
against the canonical JSON and all three source INIs. Frozen candidates were
not rebuilt, repinned, installed or described as containing these new values.
No native slot is held for this source work; the earlier menu case remains
yielded and unlaunched.

The broader INI-generation test initially rejected the deliberate difference
between new generation and its frozen historical pilot. Its comparison now
asserts the exact four historical values and the exact four newly approved
values before normalizing those differences; no historical pilot was edited.
The bounded generation test then passed. Failed and successful receipts remain
in this revision's evidence directory, with no game execution.

## Cash Delivery Persistence Blocker

The follow-up traced the actual native paths before adding a payout:

- `ArchipelagoState::loadBridgeInbound` commits item entitlements and its receipt
  cursor to the separate AP progress file. Existing unlocks/upgrades are
  idempotent; repeating a money deposit is not.
- `Player::xfer` (version 8) snapshots the player's wallet into a game save.
  There is no cash-receipt watermark alongside that wallet.
- `armMissionStartOptions(TRUE)` deliberately suppresses starting-cash handling
  on save load. That permanent floor is not a valid Supply Cache payout path.

These are separate persistence timelines. Merely adding a cash callback to
`applyReceipts` is unsafe: depositing before the receipt commit permits a second
payment after a failed commit; consuming the receipt first can lose the cash on
crash. Loading a game save made before payment restores an older wallet while
the external AP progress file still says the receipt was consumed.

An actual payout therefore needs an explicit rollback/restart contract and a
wallet-bound receipt marker, not just the approved amount. The unresolved player
choice is: **does a previously paid cache return when loading an older save or
restarting/abandoning the mission, or is it spent permanently for that seed?**
Those behaviors differ. The existing "immediate in mission, otherwise queue"
decision does not settle them. A seed-wide consumed marker alone would lose the
benefit on some reloads; a simple recount on every mission would make cash
farmable. Neither was silently chosen here.

No native payout callback, receipt cursor change, save-version change, bridge
payment or runtime effect was added. The $1,000 catalog decision remains in
place. No old profile, result, save or prepared package was touched. No additional
test suite was run: this follow-up changed documentation only, and existing
configuration tests are not cash-delivery/restart proof.
