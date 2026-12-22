# Free Upgrade Catalog Connection

The 26-entry checkpoint below is preserved history. The approved addon choice
and Radar continuation is implemented in `AP-Addon-Choice-2026-10-26.md`: 30
standalone items plus two effects through the existing Radar item, with four
intrinsic-only tokens. The earlier eight-token pending status is superseded.

October 26, 2026. Current continuation of `AP-Free-Upgrades-2026-10-26.md`.
Its four-entry limit is historical, not the current supported catalog.

The approved acquisition rule remains **receive the upgrade, get its native
effect for free**. Buildings always remain separate. Buggy Ammo stays separate.
No new item family, YAML choice, interface work, balance change, gameplay run,
deployment or combined game build is part of this work.

## Work Sequence and Evidence

Protected starting inputs and source copies were recorded before these edits in
`build/archipelago/ap-upgrade-coverage-20261026-a/`. The sequence was: exact catalog
inventory; native effect and intrinsic-grant audit; supported free grants; explicit
catalog compatibility; changed Python/bridge/native checks; fresh-header caller
compilation; preservation check. Existing dirty work was retained, not merged or
replaced. Implementation is in `codex/ap-framework-main-integration`; the authoring
branch is the read-only source for approved settings and evidence.

The source inventory has **36 distinct upgrade tokens**: 34 from the nine existing
upgrade groups, plus the already-approved Autoloader and Countermeasures. All 36
have native upgrade definitions. A command-card cameo alone was not accepted as
proof of an effect. Archived INI definitions and loose overrides were inspected;
the separate patch archive did not provide the missing definitions previously
suspected. Source reports retain both archive hashes and exact module excerpts.

## Connected: 26 Free Items

The original four IDs remain unchanged, `270100300` through `270100303`:
Autoloader, Countermeasures, Battle Drones and Buggy Ammo.

The following 22 existing-catalog upgrades now have their own free receipt path,
in this stable order, `270100304` through `270100325`:

- Advanced Training, Composite Armor, Flashbangs, TOW Missiles.
- Aircraft Armor, Black Napalm, Chain Guns, Nuclear Tanks.
- Subliminal Messaging, Uranium Shells, Rocket Pods.
- AP Bullets, AP Rockets, Anthrax Beta, Arm the Mob, Junk Repair.
- Scorpion Rockets, Capture Building, Nationalism, Laser Missiles, Drone Armor.
- Land Mines, applied to exact verified ordinary China building templates.

The generated self-contained Python witness module retains exact native labels
and usable generals. It is included in both directory and `.apworld` packages;
there is no developer-machine runtime dependency. PLAYER upgrades use the real
native completion path, including effects implemented on projectiles, Mob members,
and drones. Nationalism uses the actual native HordeUpdate/player-upgrade check:
no horde bonus or formation flag is artificially granted. Subliminal Messaging
retains the native PropagandaTowerBehavior requirement and effect.

Applicability remains conservative. Laser Missiles has verified Air Force jet
witnesses, not a fabricated bonus for every USA unit. Anthrax Beta is a separate
free item for Stealth's verified units; Toxin's existing innate Beta is not gated
behind that item. Nationalism is an item for Nuke/Tank, not a new requirement for
Infantry's innate Nationalism. Drone Armor's currently modeled player-unit path
also requires Battle Drones; unmodeled Scout/Guardian combinations do not count
as proven answers. Purchase-only buildings and research prices are not gates.
The unit still needs its own unlock, facilities, technology and separate promotion.

OBJECT reconciliation now uses an upgrade-keyed exact target table. Land Mines
cannot upgrade vehicles, enemy objects, camps or unfinished buildings. A completed
building is checked again later. Existing Scout/Hellfire conflicts remain relevant
only to Battle Drones and cannot accidentally suppress another object's upgrade.
No recyclable ObjectID cache was introduced.

Research purchase buttons remain blocked for managed free upgrades, but normal
ability commands using an upgrade token are not blocked by that purchase check.
Capture/Flashbang/Rocket Pod actions retain their native prerequisites and player
control. The native AP token query recognizes durable free entitlements without
unlocking an unrelated unit or building group. Grants still wait for persistence,
the admitted seed, the actual selected local general and finished loading.

## Intrinsic: Two Tokens, Not New Items

- `Upgrade_GLAToxinShells`: native `Chem_GLACommandCenter` grants it on creation.
  That same native building grants `Upgrade_GLAAnthraxBeta`. These effects are not
  proof that the required building exists in every AP mission or player state.
- `Upgrade_GLACamouflage`: native `Slth_GLAInfantryRebel` grants it on creation.
  No separate AP item or purchase requirement was invented for that built-in effect.

Infantry's Command Center, Barracks and War Factory naturally grant Nationalism.
Those existing native producers remain relevant; owning a free unrelated upgrade
does not imply that any of these buildings was received or built.

## Still Held: Eight Exact Tokens

- `Upgrade_AmericaScoutDrone`: conflicts with Battle/Hellfire Drone choices.
  Needs an explicit addon assignment/replacement rule before automatic delivery.
- `Upgrade_ChinaOverlordBattleBunker`, `Upgrade_ChinaOverlordGattlingCannon`,
  `Upgrade_ChinaOverlordPropagandaTower`: genuine per-vehicle addon choices.
  Needs a defined assignment rule for Nuke Overlords and Tank Emperors, not a
  hard-coded winner based on receipt or registry order. Tank's Gattling module is
  present, but its command-set conflicts and built-in tower do not justify silently
  choosing all addons. No nonexistent Battle Bunker camp variant was added.
- `Upgrade_AmericaRadar`, `Upgrade_ChinaRadar`, `Upgrade_GLARadar`,
  `Upgrade_GLARadarVanScan`: the existing **Upgrade Radar** item combines baseline
  USA/GLA behavior, China Command Center research and Radar Van scanning. Needs a
  precise free-delivery contract for each general, especially the independent
  Radar Van unit/build path. This phase does not secretly grant a vehicle, split
  that existing core item, or reinterpret historical group receipts.

Thus the exact source-token accounting is **26 connected + 2 intrinsic + 8 held
= 36**. Not every native addon choice is converted, and not every general gains
an upgrade unavailable to it in the actual source.

## Compatibility and Checks

New real Foundry exports retain seed-data version 3, but use upgrade policy
`{"schemaVersion":2,"delivery":"free"}` and exact model
`generalszh-foundry-free-upgrades-v2` or
`generalszh-foundry-free-upgrades-promotions-v2`. Durable bridge/native mode is
`free-v2`. Previous four-item `schemaVersion:1` / mode `free` remains readable and
limited to its original entries. Same-seed policy replacement is refused; old
models cannot admit new grants. No saved files or previous evidence were migrated.

- Seven new focused Python tests pass, including all 26 configured upgrades being
  rejected as unqualified combat evidence, route/build/science ownership, actual
  projectile/child witnesses, drone dependency, exact building targets and IDs.
- Two changed existing checks pass: item pool/ID preservation and actual AP world
  hooks with deterministic directory/zip packaging. The enlarged synthetic fixture
  adds locations instead of precollecting or truncating required items. Ordinary
  small fixtures keep their original default count. Full seed generation remains
  blocked on independent unfinished mission rules.
- Forty-one new network-free bridge checks pass, with 22 exact applicable typed
  receipts in the selected-general fixture. Reload, sparse AP sequence preservation,
  old/new policy admission, wrong IDs/generals and unchanged rejected sessions are
  checked on actual bridge code. Isolated managed build: zero warnings/errors.
- 209 native component decisions pass on actual extracted reconciliation methods,
  real parser/policy headers and actual bridge output. All routes, native token/type,
  idempotence, deferred mines, ownership, camp/building exclusions and old-catalog
  rejection are covered. Engine effect calls are stubs, not live-game proof.
- Four affected native callers compile against fresh headers: State, SlotData,
  ProductionUpdate and ControlBarCommand. ProductionUpdate retains four existing
  signed/unsigned warnings. No combined game executable was linked or installed.

The compiler root exited successfully, but its owned `vctip.exe` survived the
unchanged cleanup grace period. The worker closed its owned job and handles,
reporting **incomplete lifecycle**, not a clean worker pass. No cleanup rule was
relaxed and no unchanged compile was repeated.

The prior slice's old `ap-promotions-20261026-a/native-c/promotions.pdb` exception
remains: its original pre-slice bytes were never pinned, so their preservation is
unproved. This slice directs every compiler/link output into its own new folder;
the exception is not erased or reclassified as protected gameplay evidence.

## Next Legitimate Gaps

Upgraded-attacker evidence identities and actual qualified trials are still missing.
These useful items cannot create a progression counter merely because the grant
works. Earned promotion XP/point availability, independent Hold/Win requirements,
unfinished placements/variants and the held addon/Radar contracts remain separate
work. No assumed money, science points or successful fights are substituted.
Actual native effects and save/load order still require a separately authorized
combined-game check. Background-only work cannot satisfy that requirement.
