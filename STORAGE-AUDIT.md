# Storage audit: GeneralsAP

<!-- canonical-audit-path:start -->
## Run the audit from the canonical folder

Canonical local project folder on DESKTOP-N492L84: C:\Codex\GeneralsAP

Set the shell working directory to that exact absolute path before using relative paths. Start with Get-Location and Get-Item -LiteralPath on the canonical folder and this audit note. The old path C:\Users\Matt\Desktop\GeneralsAP is a compatibility junction. Use only the canonical root for inventory; do not scan the old path separately or remove it.

The 19f6 and 46e5 linked checkouts remain under C:\Users\Matt\.codex\worktrees. Use those exact worktree paths for their generated outputs; keep the D: case-v2 and 46e5 retail-normal baselines.

If an NTFS allocation command is denied but ordinary reads work, continue the audit with measured logical sizes and hashes and mark allocation unverified. If PowerShell itself fails to start, report that separately; it is not a missing folder. Don't follow nested junctions or treat duplicate paths or hashes as automatic permission to delete. Give exact paths, dependency checks and a tested restore or rebuild route before proposing a cleanup batch.
<!-- canonical-audit-path:end -->

Measured on DESKTOP-N492L84, Nov 29, 2026 UTC. Sizes are logical, not guaranteed free-space gains. No files moved or removed. Read this first, then use the existing project handoff and the exact evidence paths.

Desktop main is canonical Git; 19f6 is AP/Foundry/bridge/native, 46e5 is Combat Lab. Linked worktrees must not be moved via Explorer. Desktop build/win32-vcpkg-playtest ~4.40 GiB. 19f6 build/archipelago ~45.48 GiB; 46e5 build/archipelago ~10.33 GiB. Eight separate 333 MB Textures.big payloads sampled in 19f6 matched SHA-256; seven copies total ~2.17 GiB gross, not approved reclamation. Map archived test package cold storage vs runnable fixtures. Keep 46e5 retail-normal-native-campaign-20261124-a campaign ledger and exact evidence, dirty changes, AP receipts, current rollback and D case-v2 baseline. Don't hardlink writable modes. Compare full immutable payload manifests, not folder names.

Return a ranked proposal with exact candidate, verified dependency/owner, realistic reclaim versus gross size, canonical destination or keep-in-place recommendation, and reversible verification steps. Report unknowns. No deletes, moves, hardlinks, installs, provider calls, builds or launches. Preserve source/worktrees, saves, unique evidence, current runtime and rollback. Do not treat the raw inventory scan as approval.

## Foundry cleanup closeout — 2026-11-29

Removed only six generated static libraries from the three historical builds below. The staged executables, symbols, receipts, and compile databases were retained. All six ZIPs were verified by extracting scratch copies and comparing SHA-256 with the respective originals. The scratch copies were removed.

Original paths are relative to `C:/Users/Matt/.codex/worktrees/19f6/GeneralsAP/build`. Archive paths are relative to `D:/GeneralsAP-ColdArchive`.

| Build | Original path under build | Archive path | SHA-256 of extracted library |
|---|---|---|---|
| foundry-combined-20261025-a | foundry-combined-20261025-a/GeneralsMD/Code/GameEngine/Release/z_gameengine.lib | foundry-combined-20261025-a/z_gameengine.lib.zip | FD6442726233E4887693584DC1202A325385A212711731C7CA1C3694AF104DA9 |
| foundry-d | foundry-d/GeneralsMD/Code/GameEngine/Release/z_gameengine.lib | foundry-d/z_gameengine.lib.zip | 9FB3D65FE17642FED0EC6DC5C8EE7A38EFAC1DF4BC46FFBA95C6223C2A4D81B2 |
| foundry-mapname-20261024-a | foundry-mapname-20261024-a/GeneralsMD/Code/GameEngine/Release/z_gameengine.lib | foundry-mapname-20261024-a/z_gameengine.lib.zip | 1D4D5E891916D9EAC1EE9265F79205C74E991E50F4D8C0F15AFA75D1C11302C6 |
| foundry-combined-20261025-a | foundry-combined-20261025-a/GeneralsMD/Code/GameEngineDevice/Release/z_gameenginedevice.lib | foundry-combined-20261025-a/z_gameenginedevice.lib.zip | D6FE4C366F7E010B415840944BD72A43E2C6FBBC940E007CF16230B663C8BB04 |
| foundry-d | foundry-d/GeneralsMD/Code/GameEngineDevice/Release/z_gameenginedevice.lib | foundry-d/z_gameenginedevice.lib.zip | AA48A0F2F8A5D806E0F6B0BABB145B47E13B61677EADA850FFDD24FB177C910E |
| foundry-mapname-20261024-a | foundry-mapname-20261024-a/GeneralsMD/Code/GameEngineDevice/Release/z_gameenginedevice.lib | foundry-mapname-20261024-a/z_gameenginedevice.lib.zip | 8510A0E142AFC71A7DFA329C4772A0DE4472ED77243051379BBA6296C5A85A20 |

To restore a library without rebuilding, extract the corresponding ZIP into a new scratch directory and run `Get-FileHash -LiteralPath <extracted-library> -Algorithm SHA256`. Compare the result to the table. If it matches and the original path is vacant, copy the file to that exact path and verify its hash again. If a file already exists at the original path, check its hash and leave it in place if it differs. Keep the ZIP.

- C: original allocation removed: **1,206,468,608 bytes** (1.12 GiB).
- D: retained archive allocation: **387,776,512 bytes** (about 370 MiB).
- Net allocation savings: **818,692,096 bytes** (about 781 MiB).
- Sum of immediate C: free-space increases: **925,954,048 bytes** (about 883 MiB). The difference from the allocated-byte total was not independently explained.

This cleanup is closed. Keep pinned runtime assets and rollback evidence in place. The separate base-game libraries remain in place pending a verified recovery route.
