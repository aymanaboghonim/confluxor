# Trusted integrity for main and dev

The publisher must run from protected main, using its existing restricted GitHub App and the main-only trusted-integrity environment. It never checks out candidate code, downloads artifacts, or restores caches from candidate runs. The ordinary offline verification workflow does not receive the publisher credentials.

The trusted workflow evaluates exact open PR snapshots against main or dev. Automatic main and dev evaluation is initiated by completion of the offline verification workflow, provided GitHub supplies a single matching PR and exact head/base identity. This avoids the default public-repository restriction on pull_request_target and does not require enabling that event. Missing or ambiguous metadata is fail-closed; an operator can dispatch the trusted workflow from main with the PR number. Dispatch again after any operator review or dismissal. PRs are evaluated on the exact test merge, with the target-specific check context. The target ref is included in the protected-change approval scope, so existing approvals without it must be renewed.

GitHub can regenerate a test merge without changing either parent or firing a new offline run. Every five minutes (subject to GitHub scheduling delays), a read-only scan on main looks for missing trusted results on open main and dev PRs. Pending merge computation is revisited on the next scan. Each missing result goes through the normal per-PR concurrency group and a fresh evaluation of the current merge and both parents. A completed success or failure for that exact app, PR, target, base, head and merge is left alone, unless the pull request head disagrees with it as described below. No result or manual sign-off is copied. If a protected change needs administrator self-sign-off again, inspect the new summary and dispatch from main with the exact scope and reason. A failed result still requires investigation. All other required CI checks remain separate.

GitHub can also regenerate the test merge around a merge attempt, which leaves the required check missing. When a pull request changes no protected paths, the gate therefore records the same pass on the pull request head after the test merge result. That pass depends only on the trusted gate, the base and the head. It does not depend on a review. A new head has no result, and strict base freshness requires a new head after the base advances.

### Protected merge window

Once all other checks and independent reviews pass, dispatch the trusted workflow on main for the PR. Use the exact scope and reason when self-signing. A fresh first attempt revalidates the protected delta, current authority and unique PR head before posting a temporary head check. **Merge through GitHub while the monitor runs**, within 90 seconds. If it expires, use a new dispatch. Scheduled evaluations and reruns never grant this temporary pass.

The monitor checks again after each five-second pause. A regenerated merge must pass fresh Git object, scope and authorization checks. A changed PR, target, base, head, author, duplicate head, loss of authority or read failure ends the window. The monitor supersedes the temporary head result with a failure on exit, including after a successful merge. The ordinary test-merge check remains separate.

GitHub checks have no native expiry. Review changes and check publication are separate operations. Allow for polling and API latency. If a runner is lost or cleanup cannot reach GitHub, the head result may persist until the next successful refresh. Do not merge after the monitor stops. Dispatch again immediately after dismissal or interrupted cleanup. The scheduled scan detects an orphaned temporary head pass on an open mergeable PR and the serialized job retires it before evaluation. Strict branch freshness and independent review requirements remain essential.


For an administrator's own protected change, exact self-sign-off after inspecting the trusted scope requires a manual dispatch from main, the same author and actor numeric ID, a live GitHub repository admin permission check, the first attempt, the scope digest, and a reason. A contributor still requires an authorised non-author review. No other person's approval is required for an administrator author; all CI checks remain mandatory. The historical pre-first-release owner sign-off requires an explicitly configured owner numeric ID, the existing single-operator constraint, the manual dispatch from main initiated by that same owner on its first attempt, and the exact scope digest and a reason. It remains disabled unless the existing opt-in variable is explicitly enabled. It is not an admin bypass and cannot sign off after a non-draft non-prerelease release.

## Cutover requirements

1. Run the full required CI on the candidate and obtain exact protected-change approval under the currently installed gate. Do not disable a required check, rewrite historical hashes, or reuse a stale approval. The existing gate cannot authorize a sole operator's own PR after the transfer. The repository owner must explicitly authorize an exact, independently verified bootstrap procedure under the old required rule. No approval or check result may be fabricated.
2. Preserve all historical strict hashes and the V11 approvals. The owner authorised a separate, exact-hash CI restoration replacement set on 27 December 2026. This records authorisation, not independent release evidence. Release qualification and independent release acceptance remain required.
3. After main adopts the checked workflow, dispatch it for a dev PR and verify the real app publishes the separate **Orchestrix dev test integrity** context to the current test merge. Exercise both approval and refusal.
4. Only after the trusted publisher has been demonstrated, configure the dev-specific required context with the same app as its expected source. Retain the existing main-specific integrity check, the seven Linux, Windows and shared offline CI contexts, strict base freshness, and the existing review, ownership, CLA and deletion/force-push restrictions. Do not grant an admin bypass of mandatory checks.
5. Verify actual rules on both branches and rerun the open PRs. The temporary CLA freeze is outside this cutover.

## Three verification levels

| Target | Blocking checks |
| --- | --- |
| PR to dev | Core dependencies, governance, solution and unit regression, offline PostgreSQL scripts, four independent offline groups and real database groups 9, 11, 12 and 14 for identity, authority, migration and funding. Portal changes also run browser checks, trigger replay and cross-project isolation. |
| PR to main | All the above plus smoke tests on the four Linux and Windows host contexts. |
| Nightly and manual | All 16 Linux integration groups, five mandatory host suites plus scheduled Intel coverage, native ingress and installer coverage, and all eight qualified journey groups. |

The scope job checks the base and head of GitHub's test merge and includes both sides of renames. The short path is limited to recognised documentation, portal and selected application paths. Changes to CI, tests, packaging, platform, billing, persistence and recovery, and any unknown paths, escalate to the high-impact PR matrix. High-impact PRs run 12 Linux integration groups and smoke checks on Linux and Windows (x64 and ARM64). PRs run the offline regression on Ubuntu. Apple Silicon runs on schedule and manual qualification. Intel runs on schedule only until #7. Its failures remain visible on nightly runs. AT09 recovery runs on Linux group 4. Its guarded delivery test runs separately in the mandatory Apple Silicon host job. Failed Mac host and journey jobs retain a seven-day report with platform and engine status and fixed diagnostic labels. Raw streams are excluded from the artifact. Nightly and manual verification run the offline regression on macOS, provision PostgreSQL and the isolated VM on Mac, and require native installer and all eight qualified journey groups. The nightly schedule is 02:17 UTC on the default branch. PR jobs have a 10-minute execution limit, with the existing 5-minute limits retained for scope, architecture and aggregation. Queue time and the combined workflow duration can exceed 10 minutes. A timeout blocks the PR. Nightly and manual qualification keep their separate time limits.

The aggregate rejects missing, failed, cancelled and unexpected skipped jobs. The only expected skips are the qualified matrix on PRs and the host matrix for dev and portal scope. Require the seven shared and Linux/Windows checks on main. Remove both macOS contexts from PR requirements. Keep **Confluxor dev verification**, **Orchestrix Core dependencies** and **Orchestrix offline regression** required for dev. Retain the trusted integrity, review, CLA, freshness, access, deletion and force-push protections. Never substitute a successful placeholder for a required host.

### Extended qualification

Only scheduled and manually dispatched qualification run the exhaustive host inventories, all eight qualified groups (including legacy review and extended recovery), installed Worker group 15, V07 portable and legacy history replay, native installer suites, and staged activation, upgrade and rollback. PRs retain current schema, migration, accounting, isolation and installation incident checks. The staged runtime fixture simulates the stopped service. It cannot substitute for independent signed-package installation and upgrade evidence.

## V08 release blockers

[Run 52191281400](https://github.com/Confluxor/confluxor/actions/runs/52191281400) exposed six failing cases. The owner authorised removing these from PRs. They remain mandatory on scheduled and manual runs. A green PR does not resolve these defects.

- Group 0, AT04 - portal intent through draft publication. Keep AT05 and AT07 on applicable PRs.
- Group 1, AT08 - four outstanding parent reservations.
- Group 1, AT10 - [run 52198068663](https://github.com/Confluxor/confluxor/actions/runs/52198068663/job/161413398707) received HTTP 422 during execution before the remaining unauthorised effect checks. The owner moved this case to mandatory nightly and manual qualification.
- Group 4, AT09 and AT11 - lost-reply recovery and restore.
- Group 6, AT03 and AT06 - remote draft delivery and concurrent publication.

Restore PR coverage after reproducing and correcting each failure. Do not release until all four complete groups pass on the exact candidate.

## Release evidence

Dispatch **Offline verification** on the exact main release commit. Use a complete successful run or a complete rerun. Rerunning only the failed jobs cannot establish a single full attempt. The release verifier queries the run and its 38 jobs and requires the exact revision, main branch, workflow, manual event, latest attempt, unique names and successful conclusions. A nightly run alone cannot qualify a release.

In the independently signed release packet include a `qualification` object with positive integer `runId` and `attempt`, a `packageInstallUpgrade` result for the signed package and a `privateRebinds` map. The seven keys are `blocked_run`, `mixed_review`, `resumable_run`, `terminal_run`, `uncertain_stage_run`, `unresolved_run` and `waiting_revision_run`. Each result requires `status` equal to `passed` and `receiptSha256` for the actual evidence. Run these on an authorised isolated copy of the stopped pilot. Keep pilot data and original receipts private. The reviewer and verifier must inspect them before signing.

This is an additional prerequisite for the existing release command. Strict governance, separately adopted trust, remote rules verification and explicit publication approval still apply. The historical V13 personal-owner ruleset and repository binding must be reconciled with the organisation before release. The workflow cannot itself publish a release.

### Mandatory test completeness for release

The release command checks case evidence after the hosted qualification check. The freeze and PR levels do not collect private evidence. A green hosted workflow alone cannot qualify a release. Use Python 3.11 or newer and a clean checkout of the exact candidate. Keep all evidence in an owner-only directory outside the checkout.

```sh
umask 077
python3 -I -B governance/release_completeness.py inventory --output "$PRIVATE/inventory.json"
```

1. Before running tests, save the complete discovery output from each framework or bespoke runner. Build `catalog.json` as a map from every inventory suite to a map of case ID to source ID array. Include all parameter instances, installed and external tests, package/install-upgrade and each private pilot suite. Use the exact source ID for a named declaration, with an optional nonempty `[parameter]` suffix. For file-level harnesses use stable runner case IDs. Put the primary source first and include any supporting files in the array. Every inventory source must be accounted for. A null suite count means discovery supplies the count. Never infer the expected list from successful results. The signed inventory preserves the six explicit V1 withdrawals and their reasons separately. No pass records are accepted for these retired selectors. Their replacement functional checks and all discovered source entries remain mandatory.
2. Execute on the same commit and tree. Retain original logs and independent discovery in private storage. Each runner must export one JSON Lines file in the private events directory. Emit a header before execution, one event for every case as it finishes, then the final status and real exit code. Use the actual identifiers. Compute discoverySha256 from that suite's catalog object using Python `hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()`.

```jsonl
{"suite":"example","commit":"<candidate SHA>","tree":"<tree SHA>","runId":123,"attempt":1,"discoverySha256":"<suite discovery SHA-256>"}
{"case":"tests/example.py::test_one","status":"passed"}
{"status":"completed","exitCode":0}
```

3. Use a fresh private output directory. Assembly retains the original streams in `packet.json.evidence/` by SHA-256 and derives every report from those streams. The release gate replays them. Missing, duplicate, failed, cancelled or skipped cases block qualification. Re-run the full qualification after a change or partial retry.
4. Assemble the bundle using the actual hosted run and attempt.

```sh
python3 -I -B governance/release_completeness.py assemble \
  --catalog "$PRIVATE/catalog.json" --events "$PRIVATE/events" \
  --run "$RUN_ID" --attempt "$ATTEMPT" --output "$PRIVATE/packet.json.tests.json"
```

5. Use the printed receipt hashes for the corresponding packet receiptSha256 fields and the final digest for top-level testCompletenessSha256 in packet.json. Both independent signers must check discovery against the candidate, inspect the original outputs including the seven private rebinds, verify all mappings and sign the same packet before running the existing release command. Never upload pilot evidence. Only the authenticated release check returns verifiedTestCases. Inventory and assembly cannot authorise publication.

Static discovery reads committed files and common Python, .NET and JavaScript/TypeScript declarations. Runtime-generated cases and custom harnesses require runner enumeration and independent reconciliation. Missing runner exports block release. A file-level match alone cannot establish how many cases a custom runner should emit.

### Protected merge transition (#113)

If a previously monitored test merge disappears while GitHub still reports an open PR,
first supersede the temporary head success. Only a fresh confirmation that GitHub
merged the same PR, author, target and head can finish this transition normally.
An unavailable or unconfirmed result fails closed. No approval is reissued.
For a monitor failure, check the exception class in the trusted workflow and verify
the latest head result. Never publish API bodies or credentials in diagnostics.

If the target advances or GitHub reports a closed PR, the same retirement happens
before reconciliation. Three bounded reads allow GitHub to finish updating the PR.
The final merge must have the approved base and head as ordered parents and the
tested tree. A changed or unverifiable result fails closed. No polling during this
confirmation issues or renews a successful check.
