# Mission Evidence Admission

Implemented offline in `codex/ap-framework-main-integration`, October 30, 2026.
Sequence: preserve exact dirty bytes, add the admission boundary, connect actual
mission rules and promotion selection, test only changed paths, reproduce the
old reference-only control, compare protected data pins. No game, GUI, server,
native compiler, Tank package change or archive operation.

## Closed Implementation Gap

Previously `foundry_missions.validate_alternatives` accepted a route when its
reference string appeared in `QUALIFIED_EVIDENCE_REFS`. No evidence bytes,
source/runtime provenance, completeness or freshness were required. The list
was empty in production, so this was a future-admission gap, not an observed
incorrectly enabled mission.

`mission_evidence.validate_route_evidence` now also requires:

- The exact map, stage, general, unit IDs and separate sciences of the route.
- An independently approved digest of the entire evidence envelope, not an
  approval or success field supplied by that same envelope.
- Matching current source and combat-profile hashes, recomputed from content.
- Matching trusted executable, map and loaded-data identities plus an explicit
  observation-contract identity. No machine paths or retail assets are embedded.
- A bounded, nonempty observation payload whose bytes match its digest.
- A registered native observation verifier returning actual boolean completion,
  valid setup and establishment of this stage, with no unresolved issues.
  Missing verifier, exceptions, incomplete/unknown results and issues reject.

Freshness is exact identity compatibility, not a guessed expiry period. Changed
content, combat settings, executable, map, loaded data or observer contract
cannot silently reuse an earlier qualification. A label alone is still
insufficient even if someone adds it to the legacy reference list.

Actual `mission_access`, rule installation and readiness checks already use
`validate_alternatives`, so they receive this boundary rather than a parallel
permissive checker. Promotion-item selection now passes the same current bundle
when selecting mission alternatives; it cannot admit a route without verifying
its content context. Existing same-general, building, unit and separate-science
ownership checks remain in place. Win still needs Hold on that same general.

The existing AP packager includes the new module in both directory and `.apworld`
outputs. No new launcher, recorder, item mode, mission threshold or route was added.

## Deliberate Native Boundary

All production mission alternatives, approved evidence records/digests, trusted
runtime contexts and observer-verifier registries remain empty. No whole-mission
observer contract has been qualified. The existing exploratory Tank Pathfinder
recorder and preserved Easy root kills do not establish Hold or Win and are not
registered as verifiers. Camp combat evidence is not a whole-mission witness.

Before a real route can be admitted, the existing recorder must provide complete,
identity-bound observations that establish the separately supported mission
stage, and its validator must check those observations against the expected run,
route and current provenance. A trusted runtime-context receipt must independently
establish the actually loaded map/executable/data. Self-reported envelope fields
alone cannot provide either fact. How a particular mission is held, its real
pressure and a noncircular way to win remain unproved; no timer, money floor,
promotion budget or Ambush mandate was invented here.

The schema only carries the already-supported unit/science route shape. Building-
only, upgraded or power-dependent mission alternatives are not newly supported.
Earned promotion availability remains fail-closed; free upgrades do not become
qualified counters, and buildings remain separate requirements. No human Foundry
row-review workflow is required by this implementation.

## Verification

Evidence: `build/archipelago/ap-mission-evidence-20261030-a/`.

- Eight new tests cover exact reviewed records, reference-only rejection,
  missing verifiers, changed bytes, malformed/oversized observations, stale
  source/runtime context, incomplete/suspect/unknown verifier results, verifier
  failure, wrong route/general, actual AP location ownership, promotion-pool
  admission and directory/archive packaging.
- Nine existing synthetic mission ownership tests and eight separate-promotion
  tests pass. The older ownership-only fixtures explicitly isolate admission;
  the new integration tests exercise the real boundary with test-only records
  and a test-only verifier. None qualify native gameplay.
- A control executed the preserved pre-edit mission module: a listed reference
  with no proof was accepted there and rejected by the current implementation.
- Protected settings/evidence files were compared against existing pinned
  hashes; the exact count and exclusions are in `verification.json`. Large
  unrelated retail binaries were not rehashed or written. Original dirty bytes
  of edited implementation/tests are in `before/`.
- All owned console checks completed with exit zero, closed handles and empty
  jobs, without forced cleanup. No broad historical suite was repeated.

The prepared Tank runtime, profile, candidate, manifests and historical source
locks were not rewritten or repinned. This new Python admission implementation
postdates that frozen package; do not relabel the old package as containing it
or waive any source-lock mismatch when preparing a later package. No native
gameplay or mission qualification is claimed.

## Existing Recorder Connection

The next source-only step connected the existing native Tank recorder to the
actual AP admission boundary. The strict reader now lives in the shipped world
module `tank_observation.py`; the existing console inspector imports that same
reader instead of maintaining another parser. Native recording bytes, callbacks,
combat settings and frozen candidate packages were not changed.

`mission_recorder.py` recognizes only the explicitly unqualified
`tank-pathfinder-observation-v3-unqualified` contract. Diagnostics bind the run,
source/combat identities and the recorded Air Force -> Tank context. Stream
closure requires a pre-clear snapshot, ordered clear/reset/return boundaries,
resolved purchase/kill pairs, no trailing records and a nonsaturated stream.
It is labelled `stream_lifecycle_closed`, never complete mission or clean native
process exit. The engine-return callback precedes engine destruction.

The real `validate_route_evidence` path invokes this reader when the known
contract has no qualified verifier, then ALWAYS rejects it with the missing
proof reasons. A well-formed recording or script victory cannot act as a
fallback verifier. Existing approved-envelope hashes and trusted contexts are
still required before these diagnostics run; imported self-approval is not used.
Production alternatives, qualified references, runtime contexts, approved
records and verifier registries remain unchanged and empty.

Native v3 does not record exact owned unit/science inventory, independently
loaded executable/map/data hashes, normal process/job settlement, or qualified
Hold criteria. Those are genuine remaining observations, not values recoverable
from group unlocks, Pathfinder flags or a victory script callback. No stronger
positive admission is supported by the existing recorder. Future evidence must
provide these facts under a separately reviewed contract; do not reuse this
unqualified contract as proof by merely adding its name to a registry.

Verification: `build/archipelago/ap-mission-recorder-connection-20261030-a/`.
Twenty-five focused tests passed: five new connection tests, eight existing
admission tests and twelve existing recorder tests. They exercise synthetic
native-format records through actual mission alternative admission, incomplete
and mismatched records, stream-versus-process distinctions, the shared CLI
reader, and both directory and `.apworld` packaging. Independent read-only
review found no concrete blocker and confirmed unconditional rejection in the
known-unqualified branch. Owned console jobs settled empty with handles closed.
The optional AP `_speedups` extension was unavailable; tests used the supported
pure-Python fallback, not a failed or skipped test.

Exact pre-edit dirty bytes of the two changed existing files are preserved in
`before/`. The synthetic runtime manifest/native hashes were rechecked unchanged;
no retail archives were read or copied. No existing package/source-lock receipt
was edited or relabelled as containing these new modules. No game, desktop,
audio, AP server or real connection was used.
