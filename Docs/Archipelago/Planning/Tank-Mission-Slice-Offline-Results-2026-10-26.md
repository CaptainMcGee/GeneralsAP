# Tank Slice: Offline Results and Remaining Work

**Continuation:** the compiler-helper issue and connected progress checks have
since been resolved offline. See
[Tank-Mission-Slice-Offline-Continuation-2026-10-26.md](Tank-Mission-Slice-Offline-Continuation-2026-10-26.md).
The receipts and incomplete build status below describe the first pass and are
retained rather than rewritten into successful results.

October 26, 2026. Work is in `codex/ap-framework-main-integration`.
This is a partial implementation, not a completed seed or a gameplay pass.
No game, GUI, browser, server, audio device, simulation or installation ran.
The authoring checkout and prior results are protected inputs, not output targets.

## Prepared Content

The current proposal is `build/archipelago/tank-slice-20261026-a/proposal-v3/`.
Earlier output directories and failed receipts remain untouched.

| Camp | Exact roots | Proposed requirements | Proposed center |
| --- | --- | --- | --- |
| Easy | 8 `Tank_ChinaInfantryRedguard` | Anti-Rifle Infantry; no gate | 750, 1300 |
| Medium | 4 `Tank_ChinaInfantryTankHunter`, 2 `Tank_ChinaTankBattleMaster` | Existing Anti-Rocket Infantry, Anti-Tank and Hold | Existing 1370.60, 731.44 |
| Hard | 4 `Tank_ChinaTankEmperor`, 4 `Tank_ChinaVehicleHelix` | Anti-Elite, Anti-Air and Win | 2000, 2100 |

Medium retains its `c00` identity and six original root/location IDs. New camp
identities are allocated through the copied persistent registry: Hard `c01`,
Easy `c02`. Names and order do not allocate IDs. There are 22 camp roots and
the existing Tank victory location; passengers, Mob members and drones add none.
The existing global eight mission-victory slots remain identifiable in the wire
format; they are not eight newly authored Tank locations.

Full sampled footprints, terrain/stability, obstacles, sampled connectivity,
boundary separation and a mission route around the proposed defend circles pass.
Exact packaged native geometry identifies invisible audio markers as nonblocking;
unknown obstacles are not broadly ignored. Radii remain 225/375/500. Native
pathfinding, script interaction and actual availability of the mission route
remain untested. No root was silently relocated to obtain acceptance.

Frozen combat profile remains
`b1ec961f9ddf50a25a1bb44952161b4676877cc47c5dd4cfe69c5bdd7aa10e7a`.
This proposal contains zero counter recommendations. Anti-Elite combinations
and mixed-camp results are not inferred from single-unit fights.

## Optional Promotions

The retail audit starts with the actual nine general player templates and
promotion menu buttons, then follows science prerequisites and effect references.
It uses exact archive members and precedence, not the Default/demo definitions.
Result: 78 promotion families, 142 native science levels, no missing native effect
reference blockers. This inventory is not proof of their effects in a live mission.
The ten old unit-promotion IDs are unchanged; new IDs use a persistent registry.

`general_promotions: shuffled_optional` adds useful-only unit promotions and
General's Powers. `earned`, `shuffled` and the default are preserved. New policy
version 2 and `generalszh-foundry-optional-promotions-v1` keep old readers from
partially accepting new semantics. Slot version stays 3; free-upgrade policy is 3.

Each distinct AP copy grants the next exact native science level. Extra copies
do nothing. The bridge retains original AP indices and checks item IDs and
selected generals. Native reconciliation waits for committed permissions, respects
mission restrictions and grants only missing sciences. No rank, XP, point purchase,
automatic cast or replayed callback is added. Buildings and unit items remain
separate. Optional promotion-dependent units cannot satisfy required AP rules.

The selected Air Force/Tank/Toxin fixture contains 48 optional promotion copies.
This is not a 23-location playable world. Normal pool-size and progression checks
remain in force; no items were dropped and no dummy locations were added.

## Checks Completed

Receipts are under `build/archipelago/tank-slice-20261026-a/`.

Preservation: all 19,799 baseline paths were rehashed. The only 25 changed
baseline files are the intended integration source/tests/docs; all have exact
baseline-byte copies in `before/`. Two schema-document originals were recovered
after editing and verified against the original hashes, rather than claiming
they were backed up beforehand. No unexpected protected changes were found.
Authoring/submodule inputs, frozen combat settings, evidence and historical
packages remain unchanged; repository HEADs are unchanged. See
`preservation-report.json`. Git's whitespace check reports an existing blank
line at the end of Slot-Data-Format.md, also present in its baseline-byte copy;
it was not removed as unrelated cleanup.

- `python-contracts-worker`: 63 focused Python tests passed. Includes exact roots,
  stable IDs, optional classification and required-rule exclusion, old modes,
  malformed policies, progressive history, free upgrades and fail-closed generation.
- `managed/`: production bridge sources built in the console test project with
  zero warnings/errors. 735 optional promotion assertions plus the existing
  receipt suite, 21 legacy promotion, 36 medal and 28 goal assertions passed.
  These use file/session handlers and inert network state, not an AP connection.
- `native-v2/`: 2,143 actual extracted production policy/reconciliation/receipt/
  persistence and native writer assertions passed with inert engine services.
  Writer bytes passed the actual Python inspector, remaining explicitly synthetic
  and unqualified. This receipt predates the final missing-mode parser fix.
- `native-v3/`: final parser source compiled successfully, but the compiler left
  owned `vctip.exe` running. The worker performed cleanup and marked qualification
  incomplete. The produced executable was not run and is not accepted evidence.
- `proposal-v3/`: complete static three-site recommendation and 22-root content
  compilation passed; Medium and combat profile are unchanged.
- `export/`: the actual registered AP world exported all 22 exact roots and the
  optional policy. Staged Ranger -> Missile Defender -> Humvee/factory ->
  Tomahawk/technology ownership passed, including missing requirements and wrong
  general controls. Physical building/production behavior is not proved by this.
- The actual AP generation entry correctly refuses the component: independent
  Hold/Win rules and current-profile counters are missing. All 16 mission-stage
  gaps remain visible. No fill or seed generation was forced.
- Build admission has a mocked regression test: incomplete/failed/forced-cleanup
  or stale-source native checks cannot reserve output or invoke a compiler.

## Hold and Win: Separate Proposals, Not Rules

These proposals are for Air Force against Tank only. No production qualification
list is changed and no invented timer, economy floor or guaranteed promotion is
introduced. The actual mission selection remains `CHALLENGE_0` / `Mission04`,
`Maps/GC_TankGeneral/GC_TankGeneral.map`, human `ThePlayer`, enemy `AIOpponent` /
`FactionChinaTankGeneral`. Native scripts and ordinary Tank armies are unchanged.

**Hold proposal:** a maintainable base with its real Supply Center/Barracks and
an army that handles Tank's infantry and armored pressure. The first candidate
uses baseline Rangers plus received Rocket Infantry; a Humvee/factory route is
an alternative to investigate, not an extra mandatory item. Check native power,
finished buildings and actual pressure later. Do not assume the base kit always
beats an Easy camp or that simply owning money establishes Hold.

**Win proposal:** retain the practical defense and add a way to break Tank's
fortified base. The first candidate adds Tomahawks, War Factory and Strategy
Center access through the actual Air Force technology chain, with infantry/mobile
protection. Any actual air threat needs an independently verified response.
Do not substitute optional powers or Pathfinder access for an otherwise missing
required answer. Winning must be possible without clearing the Win-gated Hard
camp; destroying that camp cannot be the proof of Win itself.

Both proposals need a later authorized foreground observation of the mission.
Different selected-general routes require their own supported alternatives.
Tank victory remains distinct from its shuffled medal and from natural Boss
victory. Neither a camp kill nor a synthetic completion proves mission victory.

## Commands and Safe Stop

The console entry point is `scripts/archipelago_prepare_tank_slice.py`.
Default `inspect` is read-only. `prepare` requires explicit component, geometry,
retail inputs and a new output; `compile` consumes the separate proposal.
`scripts/archipelago_verify_tank_slice.py` stages a self-contained candidate AP
source package and exercises the actual exporter, without generating a seed.

`build` requires explicit SDK, dependency build, new output and `--checks` pointing
to qualified native component receipts whose source hashes still match. It
composes the existing candidate builder and isolated production bridge build;
`package` composes existing asset/loadout/mission helpers. Neither launches or
installs anything. These paths have not been exercised end-to-end in this pass:
the native process qualification blocker prevents candidate admission.

**Required next offline work, in order:**

1. Resolve the compiler telemetry-child lifecycle with a reviewed process-local
   approach. Do not change global settings, worker cleanup policy or retry the
   unchanged invocation for a passing receipt. Preserve `native-v3`.
2. Run the final native component check against the missing-mode parser fix.
   Then connect all 22 synthetic root completions through actual committed native
   save/outbound -> bridge mapping -> simulated acknowledgment -> reload, including
   failed commit, child/ordinary kills, duplicate callback and wrong seed controls.
   The current per-component checks do not yet prove that complete sequence.
3. Finish the affected mission/camp lifecycle component checks against the final
   source, including Air Force selection, legal production, assistance/leashes,
   guard return, ownership/reload cleanup and score return. Preserve all existing
   behavior; source inspection is not live acceptance.
4. Link one fresh isolated native candidate and production bridge, source-lock
   both and test package assembly. The managed test DLL is not a production bridge.
   Prepare the inert private overlay without duplicating retail archives.

**Delivery status:** offline data/promotion connections partially verified;
candidate not linked; AP source proposal package prepared, combined runtime
package blocked; gameplay not tested. Nothing is ready to launch automatically.
