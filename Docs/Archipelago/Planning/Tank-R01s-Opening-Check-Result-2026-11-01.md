# r01s Tank Opening Check Result

**Passed the existing recorder report and Matthew's manual check. Standing by.**

Case: `tank-mission04-59e5dd97ecbc`.
Recorder run: `228a58642abe49a9b5c9babf80161c49`.
Candidate SHA-256:
`1d52bb36ea3e343d0bd4272725b4cf186238cf54ef3f8baaf0e6edd6aa3a0b9c`.

Matthew confirmed visible/silent/$3,000, then reported that the check worked.
The recorder produced 14 records: the real $3,000 opening, nine positive supply
deliveries, and a complete save/load sequence. Save `00000000.sav` restored the
same $5,000, unit identities/templates, permissions and receipt cursor; collection
continued after loading. The final recorder status was present and the existing
production reader returned **Passed**.

The game exited normally with code 0 after approximately 473 seconds. The
supervisor reported no remaining native process and no stop reason. No second
test was started. The one-shot case is consumed and must not be reused.

Preserved records, status, save, AP state, options, logs, attempt receipt, user
confirmation and final report are under:
`build/archipelago/tank-recorder-package-20261101-b/live-20261101-b/user-confirmed-results`.
The summary is `result.json`; the unchanged existing reader's output is
`report.json`. All old failed attempts remain separate. Playtest was not used.

This establishes the tested opening/recording/income/save-load sequence only. It
does not qualify Hold/Win, counters, camp balance, other mission openings or real
AP network/reconnect behavior. No settings, authored requirements, qualification
lists or previous results were changed. Work stops here at Matthew's request.
