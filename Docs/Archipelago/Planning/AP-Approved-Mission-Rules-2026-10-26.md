# Approved Mission and Promotion Direction

October 26, 2026. Work is confined to `codex/ap-framework-main-integration`.
Matthew approved these defaults in the coordinating task:

1. Keep earned promotions and separately shuffled promotion items as choices.
   Earned access must not be circular and all simultaneously needed purchases
   must fit one real point budget. Units, buildings and free upgrades stay
   separately required.
2. Easy camps have no mission Hold/Win requirement. Medium camps require Hold;
   Hard camps require Win. A camp's counters and mission requirement must use
   the same actually playable general. Seven medals admit Boss; natural Boss
   victory completes the seed.
3. Do not impose the proposed money or production floors yet: they have not
   been validated. This does not mean money or production are combat counters.
4. Ambush is a possible GLA route, not a universal requirement. Other routes
   may count only when supported by actual evidence.

## Offline Implementation Sequence

- Pin current inputs and original dirty source before edits.
- Connect separate Hold and Win evaluation to AP mission locations and camp
  access using the same route. This first path requires actual units and their
  native building/technology/promotion prerequisites, plus separate supported
  promotion items when explicitly needed. Building-only, upgrade-dependent and
  special-power-only alternatives remain unavailable until their own route,
  item-pool and evidence contracts are connected; no free grant is changed.
- Keep the real mission-alternative catalog empty until evidence exists. A
  synthetic fixture tests the mechanism; it is never added to production data.
- Preserve earned-mode rejection of unproved rank/points, and do not treat
  separate one-point proofs as proof of a joint purchase. No test fixture is a
  native game observation.
- Verify with bounded audio-free console tests and record remaining evidence
  gaps. No game, GUI, browser, server, combined build, simulation, deployment,
  old results, or playtest installation is touched.

## Offline Result

`foundry_missions.py` now supplies the independent Hold/Win evaluation used by
the real AP mission and camp rule installers. Win requires Hold on the same
general. A camp's own counters and its mission route are also checked on that
same general. Supported alternatives must reference concrete units whose native
build facts match the general; unit items, facilities, technology and any
separate promotion still go through the existing ownership/buildability rules.
Promotion items needed by a supported mission alternative are added to the
selected-general shuffled pool. No starting-money or production floor is added.

No real mission alternative or mission-evidence qualification is present. Both
production allowlists are empty, and a reference label alone is not evidence.
The test-only alternatives and test-only qualification are injected temporarily
inside the tests. They are not bundled as real content. A future activation must
validate actual mission evidence and its provenance, provide enough progression
items, and check the real game behavior before it changes either allowlist.
At present all sixteen mission stages remain blocked, as do unproved earned
promotions. Real seed generation is not completed by this change.

Ambush is recorded as an unqualified Superweapons/GLA research lead, not a
universal GLA requirement. Its native `SCIENCE_RebelAmbush1` definition alone
does not establish AP power delivery, a legal route or a mission victory.
The current first mission-alternative shape does not admit building-only,
upgrade-dependent or special-power alternatives. Those remain blocked until
their exact dependencies, progression classification and evidence are supported.
Free upgrade delivery and buildings remain unchanged; the absence of an
upgrade-dependent alternative is not permission to grant one.

`scripts/archipelago_audit_promotion_definitions.py` reads local native INI
definitions without changing them. The inspected `Science.ini` specifies one
General's Point each for Marauder and SCUD, both requiring GLA rank 1;
Pathfinder and Rebel Ambush 1 require rank 3. The inspected `Rank.ini` grants
one point at rank 1 and lists rank 3 at 1,500 skill points. A separate arithmetic
check demonstrates that one point cannot buy both rank-1 GLA promotions.
It does not establish loaded runtime files, available XP, mission script changes,
available points after other purchases, or an AP-reachable route to earn them.
In particular, rank and points must never be inferred from this audit alone.

Nine synthetic mission tests, five science/arithmetic tests, and 24 affected
existing tests passed. Two arithmetic tests were rerun after tightening malformed
cost handling. Tests use the real AP `CollectionState`, location rules and
registered-world packaging where relevant; synthetic unit names, alternatives,
and evidence references are not combat or mission observations. The optional
AP speedup extension was absent and its pure-Python fallback was used.

Receipts and the preservation report are in
`build/archipelago/ap-approved-missions-20261026-a/`. The earlier dirty
`promotions.py` bytes were pinned before editing; its existing backup in
`ap-addon-choice-20261026-a/before/` has the same pinned SHA-256. No game,
browser, GUI, server, native compiler or combined candidate was launched.

## Exact Remaining Evidence

- Each mission needs a noncircular, map- and general-specific way to earn the
  relevant rank and points, including all purchases needed at once. Native map
  script semantics and their effect on rank, XP, caps and science availability
  remain unverified. The audit's numeric arithmetic is not connected as an AP
  earned-promotion permission.
- Each of the eight missions still needs independently supported Hold and Win
  alternatives. Combat-lab camp wins do not prove a whole mission can be held or
  completed. Map layout, scripted attacks, selected-general alternatives and
  real delivery of any special power need qualification. Win must not depend on
  a Hard camp whose access itself depends on that same Win.
- Building-only defenses, upgrades used as mission requirements and Ambush need
  exact runtime/ownership, item-pool/classification and evidence handling before
  they can enter the mission catalog. Do not impose an arbitrary Ambush mandate.
- Compatible camp evidence, real placements, and a separately authorized combined
  build/live check remain independently unfinished. Seven medals only unlock the
  Boss; actual Boss victory remains the completion event.
