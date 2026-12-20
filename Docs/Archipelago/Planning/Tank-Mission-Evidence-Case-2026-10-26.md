# Tank Mission: Source Findings and Evidence Case

October 26, 2026. Offline only. This is not a launch permit, a qualified
mission route, or a change to saved AP logic or combat results.

## What the Existing Files Establish

The earlier source review matched the editor's Tank map to the retail archive
and identified the Air Force challenge as `CHALLENGE_0`, `Mission04`,
`GC_TankGeneral`. Its player template names the Air Force Command Center and
one Dozer. The template's `StartMoney = 0` is not proof of the actual starting
bank: mission scripts and runtime setup still need to be observed.

The new read-only inspector parsed all 443 side scripts in that exact map:
265 neutral, 174 Tank opponent, four player and zero civilian. Its input map
hash is `a70ac3b0ed16442b6783784bb4dc0ca4fcd05a194ca208ba4463ca2c174f836c`;
the previously reviewed script-block hash matches. Every parsed condition/action
had a stored name. This is structure and static references, not proof that every
script runs, that no other runtime data changes it, or that the player can win.

The USA win/loss enable script explicitly lists Air Force, Laser and
Superweapons generals. The Air Force-compatible victory chain is:

`Win_Loss_Enable - USA` -> `END_Start_USA` -> `END_Cheer_USA` ->
`END_Audio_USA` -> `END_Final_USA` -> native `VICTORY`.

The start condition checks `PLAYER_ALL_BUILDFACILITIES_DESTROYED` for
`AIOpponent`. Current engine source implements that as the enemy player having
no remaining build facilities. This identifies the map's win trigger; it does
not establish what a player must build or how to reach those facilities.
The same map's normal-difficulty team definitions include Battlemasters,
Gattling and Dragon Tanks, Emperor, Troop Crawler, MiGs, Helix and Red Guards.
Those are configured team templates, not guaranteed observed attack timings.

The native kill path awards general skill points from the victim template and
veterancy, but excludes under-construction targets and can return early for a
non-playable side or other conditions. Thus a camp kill sending an AP check is
not by itself proof of usable XP. Current loose definitions list Pathfinder as
rank 3 / one point, and rank 3 at 1,500 skill points; loaded mission data, caps,
unspent points and a noncircular path to earn that rank are not established.

The saved evidence recovery reports 45 verified historical records but **zero
approved counters under the current profile**. Its older diagnostic fights can
inform what to inspect; they are not current camp or full-mission proof. The
earlier Tank camp was a six-root component fixture and hit guard/path warnings;
it is not an approved placement or Hold/Win result.

## Smallest Candidate to Check Later

One exploratory, separately authorized **Air Force versus Tank** mission on
normal game difficulty, using a fresh private runtime and the current combined
candidate, not playtest and not the stale October 25 binary. Keep current combat
settings, native mission orders and resources; no Combat Lab auto-orders, free
money, forced power, hidden game launch, or fabricated victory. The current
background policy forbids all game/GUI launches until a new foreground request
and launch-path review. Do not reuse the consumed Tank case or permit.

Use an explicitly labeled test-only AP inventory, without claiming it came from
a generated seed. The existing build facts identify this candidate:

- `Shared Rocket Infantry`: Air Force Missile Defenders; normal starting
  Command Center/Barracks permissions still apply.
- `Shared Infantry Vehicles` and `Shared War Factories and Arms Dealers`:
  Air Force Humvees and their actual factory path.
- `Shared Artillery`, `Shared Strategy Buildings`, and the same factory:
  Air Force Tomahawks and their actual technology/producer path.
- `Shared Miscellaneous Infantry` is present only to inspect Pathfinder after
  its separate promotion is earned. Do not use a Pathfinder or that promotion
  while collecting evidence for the base Hold/Win candidate.

These are **hypotheses, not recommended AP requirements or promises of a win**.
Their native starting-item flags come from the saved source build facts; actual
starting buildings, power, cash, resource access, unlock delivery and legal
production remain to be observed. No upgrade items, General's Powers, extra
units, cash/production buffs or other faction items should be granted merely to
make this candidate succeed. Record any native starting assets and effects.

1. Record the exact build/profile/map hashes, selected general, normal difficulty,
   received AP items, real starting money and resources, rank, XP, available
   points, legal production buttons, and the proposed camp/guard warnings.
   Stop on the previously observed path/guard issue, missing item delivery,
   invalid ownership, or other setup problems. Preserve the existing old case.
2. Naturally build and defend with the candidate units. Record the actual
   attacking units, timing, losses, resource/rebuild situation, and whether the
   base stays functional. An exploratory observation period is not automatically
   a final Hold threshold; absent a supported threshold, Hold stays unqualified.
3. Without Pathfinder, other unlisted promoted units or powers, record real XP
   and rank gains from independently reachable enemies. At the genuinely reached
   rank, record all points, already-purchased sciences, actual prerequisite and
   availability flags. Only then try the ordinary Pathfinder purchase, record the
   exact point cost and whether the separately unlocked unit is buildable.
   This would demonstrate only this tested path, not every mission or point
   allocation. Never assume one point can buy two promotions.
4. Continue the same mission without using Pathfinder for the proposed base
   route. Observe whether the candidate can reach and destroy all enemy build
   facilities and trigger the normal victory event; log any necessary camp
   clearing and confirm no Hard-camp/Win circularity. Failure or an unresolved
   attack is evidence too. Do not upgrade it to an AP rule from one attempt.

If this exploratory attempt succeeds, determine a reasonable repeatability
standard and qualifying evidence contract before admitting a specific route.
Separate checks are still needed for other generals, missions, promotions,
special powers and relevant configurations. A single success does not establish
an XP guarantee or all 16 Hold/Win rules.

## Checks and Limits

The source inspector and focused parser tests live in
`scripts/archipelago_inspect_tank_scripts.py` and
`scripts/tests/test_tank_script_inspection.py`. The first four-test run had
three passes and one deliberately malformed-key test failure: the fixture had
changed the wrong byte. The failed receipt is preserved. The corrected negative
test and a separate victory-chain test both pass; the earlier three unaffected
tests were not rerun. No native game or mission was run.

Receipts and script findings are in
`build/archipelago/ap-tank-mission-source-20261026-a/`. The script report lists
static candidates and explicitly sets mission/XP proof to false. The current
mission-alternative and evidence-qualification lists remain empty; all sixteen
stages and earned promotion access remain unproved.
