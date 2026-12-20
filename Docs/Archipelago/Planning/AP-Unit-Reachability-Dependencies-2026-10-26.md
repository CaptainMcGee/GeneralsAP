# Unit Reachability Dependencies

October 26, 2026. Read-only follow-up to the exact-unit evidence fix. No game,
browser, AP server, native-engine test, compiler, deployment or playtest write.
No promotion permission, item effect, combat balance or Hold/Win rule was added.

## What Is Actually Connected

The current path is `evidence_counters` -> `unit_matches_counter` ->
`camp_access` -> `unit_buildable`, installed through
`rules.install_foundry_camp_rules` on real AP locations.

The exact proved native unit must match the established evidence variants.
The same selected general must then meet both the authored item requirements
and a verified native production path. Nested native AND/OR requirements are
evaluated against actual AP ownership; starting permissions are explicit.
Wrong-general units, missing buildings, technology and separate promotions do
not become available just because another faction owns something or money is high.

The previous focused pass's 23 checks include actual AP CollectionState/Location
installation, missing buildings/technology and separate promotions. They were
not rerun merely to produce a fresh receipt. Current source hashes and a new
read-only trace are saved in `build/archipelago/ap-unit-reachability-20261026-a/`.

## Current Saved Catalog, Not A Playable-Seed Claim

Of 277 saved entries, 213 have verified native build paths; the other 64 stay
unavailable. Across those saved routes, giving the diagnostic every supported
AP item reaches 194 entries without promotion permissions and 213 only if a
hypothetical callback grants every needed science. All referenced item effects
in those verified paths have existing bindings; no additional building/item
connection defect was demonstrated. These are upper bounds across the catalog,
including ordinary base-faction entries and preserved legacy aliases, not the
number of legal or combat-tested units for a seed's three selected generals.

Nineteen saved entries reference seven sciences. Do not create seven new
promotion items indiscriminately: some references are ordinary base factions,
excluded combat units, or duplicate metadata aliases. For the nine supported
named generals, the distinct native references are:

- Pathfinders: Air Force, Laser and Superweapons; `SCIENCE_Pathfinder`.
- Marauders: Demolition and Toxin; `SCIENCE_MarauderTank`.
- Nuke Cannon: Infantry; `SCIENCE_NukeLauncher`.
- SCUD Launchers: Demolition and Toxin; `SCIENCE_ScudLauncher`.
- Stealth Fighters: Laser and Superweapons; `SCIENCE_StealthFighter`.

Stealth Fighters remain outside the combat matrix. Generic Paladin and Hijacker
references must not be mistaken for legal selected-general attacker routes.
The two Toxin aliases do not create additional native units or science costs.
Exact engine labels are retained in `promotion-dependency-b.json`. The earlier
explanation included ordinary Base routes because its filter admitted `None`;
that audit-only mistake was corrected and its rejected output retained. No AP
rule, authored input or combat result was changed by either explanation.

## The Precise Missing Connection

The real registered `rules.set_rules` currently calls
`install_foundry_camp_rules(world, bundle)` without a `native_science` callback.
The installer defaults that callback to `None`, so native science requirements
remain false. This is intentional refusal of unfinished progression, not an
error to repair with `True`, a unit unlock, a medal or more money.

Matthew already approved designing earned and separately shuffled promotion
choices. Neither is implemented or enabled in the current world. Completing
that feature requires actual earned-rank/available-points rules, or exact
separately delivered science items with stable IDs and save/reconnect handling,
then connecting the chosen seed policy to this callback. The draft proposal
does not supply an executable earned-points availability rule. No science or
points may be assumed just to get generation through this gate.

Upgraded-attacker trials are also deliberately excluded by `evidence_counters`
when they contain research upgrades, salvage flags or special micro. Defender
loadout support is not proof the player owns research. Such trials need an
explicit native research/acquisition and AP ownership connection before they
can establish a counter; this pass did not promote any of them or run new fights.

The immediate Tank guard fixes are still source/compile-only. They need a fresh
isolated combined candidate before a separately authorized game check. That
build, live acceptance, complete placements, independent approved mission rules
and missing compatible combat proof remain separate dependencies. Compiler-helper
cleanup does not prevent this source investigation, and was not retried.
