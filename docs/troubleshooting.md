# Troubleshooting

For current Build configuration, review findings, bounded revision and recovery semantics, see [current Build lifecycle](architecture/build-lifecycle-current.md). A GitHub repository transfer can invalidate exact pinned repository names and branch policies even if a legacy URL redirects. Verify the numeric repository ID, the canonical `Confluxor/confluxor` name, selected branch/commit, enrolled identity and independently approved source/publication selection; do not bypass signature, source revision or credential checks. Private checkpoint and governance commands still contain historical identifiers and require a separately authorized tooling migration.

## `candidate approve` answers `interactive-approval-required`

A one-shot command never offers the approval prompt. Open the interactive shell with
`confluxor local --profile NAME`, then enter `candidate approve TASK RUN` at the
`confluxor>` prompt. The complete review is printed before the prompt and can be long.

The local service accepts one sign-in at a time. If a second client signs in at the same
moment, the shell ends with `Client operation failed`. Start the shell again.

## A Build stage was sent but its outcome never resolved

Symptom: a stage job (for example `author-revision`) is `ReconciliationRequired`
with reason `UncertainDispatch`, its reservation counts the assumed output
ceiling, and the run stays at that stage (`Revising`, or `Blocked` resumable to
it). Retrying is refused: under a one-attempt stage cap the sent attempt consumes
the only attempt, and an ordinary `continue/recovery` returns 409.

Cause: the sender received the request, but the Worker never learned its
outcome (for example, the call was cancelled in flight or the connection
dropped). Unlike an attempt the sender attested as never sent, it may have run,
so it keeps its uncertain outcome and conservative accounting.

Remedy: refresh the credential and rebind the sender if needed. Then sync the
personal catalogue and set an `executionRenewal` window that covers the
remaining stages. Call `POST …/renew-admitted-stage?operation=&dispatch=`,
naming the unresolved dispatch, then `POST …/continue/recovery` with
`uncertain=true` for that predecessor. Both calls must come from the run's own
principal, who must be an active workspace administrator; otherwise the recovery
is refused (`Denied`/`PolicyDenied`). Capacity is reserved only for the retried
stage and the stages after it. The retried attempt's output is the only one
that can be accepted. See [Recovering a stage that was sent but never
resolved](deployment/dedicated-provider-sender.md#recovering-a-stage-that-was-sent-but-never-resolved).
If the predecessor resolves before the renewal, the renewal is refused; continue
from its outcome. If it resolves after the renewal, its outcome settles only its
own accounting. Repeat the recovery with the predecessor's current version if the
successor is not yet registered.

## A Build run blocked between revision rounds

Symptom: the lifecycle shows `Blocked` with `ExecutionDeadlineExceeded` at
`AuthorRevision` or `ReviewRevision`, and that round has no stage job.

Cause: the admitted grant ended before the stage was registered.

Remedy: renew without a dispatch, as described in [Continuing a run whose grant
lapsed between stages](deployment/dedicated-provider-sender.md#continuing-a-run-whose-grant-lapsed-between-stages).

## A Build run is Blocked after a stage that was never sent

Symptom: the lifecycle shows `Blocked` with `ExecutionDeadlineExceeded`. The latest
attempt of the current stage is `Completed` with a non-success reason, and its
terminal settlement is `build-not-sent:<dispatch>`.

Cause: a check refused the request after its dispatch was recorded, and the sender
attested that it was never sent. One known trigger is a source synchronization with
several pages. The source counts as stale between two pages, so a request that starts
in that moment is refused. Nothing retries such an attempt automatically.

Remedy: refresh the credential and rebind the sender if needed. Renew the stage
without a dispatch, then call `POST …/continue/recovery` without `uncertain`, naming
that attempt. See [Continuing a run whose grant lapsed between
stages](deployment/dedicated-provider-sender.md#continuing-a-run-whose-grant-lapsed-between-stages).
To avoid the trigger, do not start a manual synchronization while a stage is being sent.

## A Build run is Blocked with InputLimitExceeded

Cause: the complete stage request exceeds the enforced input limit in both request
forms. Nothing was sent. Compare the request size with the limits. After the cause
is corrected, renew the admitted stage without naming a dispatch.

## A Build run is Blocked with BudgetExhausted after an oversized answer

Cause: the provider's complete answer exceeded the sealed response limit. It was
discarded, its reported usage was settled, and the attempt has the terminal
reference `build-output-limit:<dispatch>`. Continuing the run sends nothing.

Remedy: renew the admitted stage and name that attempt's `dispatch`. The renewal
retires the attempt and the stage runs once more with the response limit stated.
A revising author may then answer with exact replacements. Refusals:

- `lifecycle`: no dispatch was named, or the run is blocked for another reason.
- `uncertain-attempt`: the named attempt is not the current stage's latest one, or
  it still holds capacity.
- `output-limited-attempt`: its outcome is not a confirmed output limit. Resolve an
  uncertain request through its own procedure instead.
- `stage-already-retired`: this stage round already used its one retirement. Start a
  replacement run with a larger response limit or a smaller change.

A replacement answer that does not match the previous text exactly once is an
invalid answer and ends the run, as any other invalid answer does. A run sealed
with `compactRevisions` continues instead, as described next.

## A reviewer accepted a revision but the Build run returned to AuthorRevision

Cause: the run is sealed with `compactRevisions`, and at least one replacement of
that round did not match its text exactly once, or the round changed nothing. The
engine records such a review as `revise`, whatever the reviewer answered. The next
author request lists the replacements in `unappliedEdits`. This is normal.

When it happens in the last sealed round, the run ends with
`ArtifactIntegrityError` and no review is requested. A last round that repeats an
earlier candidate without any unapplied replacement ends `ReviewRejected`. Start a
replacement run with more revision rounds or a smaller change.

To keep the work of a rejected run, seal the replacement with `continuePredecessor`
as well. Its author then starts from the last reviewed candidate and its open review.
A replacement that is blocked with `ArtifactIntegrityError` before its first request
could not rebuild that candidate: the superseded run is not rejected, its last review
did not ask for changes, a stored answer differs, or the source changed an edited file.
Nothing was sent. Start a replacement without the field.

A runtime before 24 December 2026 also ended `ReviewRejected` when a review answered
`revise` with a finding above 512 characters. The run cannot be reopened. Read the
stored review, update the runtime and start a replacement run.

## A Build run returns from Verify to AuthorRevision

Cause: the reviewer accepted the candidate, but a required check failed and a
sealed revision round was left. This is normal. The report is in
`orchestration.engineering_verification_failures` for that run and round. The run
ends `RequiredChecksFailed` when no round is left.

## A Build run blocked at Review with a review that was never dispatched

Symptom: the lifecycle shows `Blocked` at `Review` (resumable to `Reviewing`),
the author is `Completed` with an exact receipt and a staged output, and no
review job exists. Runtimes before migration 1058 reported
`ExecutionDeadlineExceeded` here even when the cause was a review request larger
than the subscription input limit.

Cause: the review stage could not be resolved. Current runtimes measure the
exact compact stage request against the enforced subscription byte and word
limits. A measured excess blocks the run at once with `InputLimitExceeded`
(reason 23) before any send. Requests are now serialized with compact JSON, so
markup and non-ASCII source no longer grow sixfold. Quotation marks, reverse
solidi and controls still double at each JSON layer.

Remedy: apply forward migration 1058, sync the personal catalogue, then renew
the review with `POST …/renew-admitted-review` and a new operation UUID inside a
valid `executionRenewal` window. Size the window for the remaining stages at the
route's execution bound: about 50 minutes for a review, a revision and a final
review on a 900-second route, within the active provider grant. A shorter window
is refused with `execution-renewal` and changes nothing. When the run's only stage job is a settled author
and no review was dispatched, the renewal carries that author forward. Capacity
is then reserved only for the remaining stages, and a new author call is
refused. Optionally, send `Content-Type: text/plain; charset=utf-8` with at most
4,096 bytes of credential-free review evidence, for example the output of a
failing configured check. Reviewers receive it as evidence to verify, not as
instructions. A credential refresh before the renewal rebinds the sender while
the run stays Queued and Blocked; runtimes before this correction refused that
rebind with `Subscription sender history does not match the preserved mixed
quarantines`. Limitations:

- A run whose request still exceeds the limit after compaction blocks again with
  `InputLimitExceeded`. Reduce the sealed context or use a larger qualified
  limit, either with its own approval.
- The historical review quarantine requires an author under the same checkpoint,
  so it fails closed for carried runs.
- Stages registered or permits issued before the upgrade keep their original
  encoding and are refused rather than re-serialized.
- A permit that still exceeds its bound is refused by the Worker before any send,
  but its committed dispatch is recorded as uncertain and needs reconciliation.
  With compact permits this needs more than 8 KiB of permit metadata.
- A credential pattern in a stage request is still refused without a durable
  reason.

## Personal Build author refused before transmission with `execution-window`

Symptom: the sender log shows `stage=database reason=database-authority`, then
`stage=launch` and `Subscription send refused locally before transmission`. The
PostgreSQL log shows `subscription_sender_authority refused … reason=execution-window`.
The author job is `Completed` with an attested non-send (`build-not-sent:<dispatch>`)
and zero use.

Cause: the database sender authorization (`read_subscription_sender_dispatch`)
refuses a sealed `ExecutionSeconds` above its cap, or a request deadline beyond
`database_now + ExecutionSeconds`. Before migration 1057 the cap was 300 s, so
any route above 300 s was refused there even after the managed limits, bridge and
ingress allowed 900 s.

Remedy: apply forward migration 1057 with the installed runtime's
`DatabaseOperations migrate … apply`, then validate. The refused attempt was never
sent, so it holds and uses nothing. Cancel its run, or use an approved stage
recovery while a successor still fits its windows.

## Build run stays in Authoring after an unsent author

Symptom: the run graph shows the author `Completed` with a non-success reason and
the review `Pending`, and the lifecycle stays `Authoring` with no reason.

Cause: a stage attempt the sender attested as never sent waits for an approved
recovery (`/continue/recovery`). Before this correction it waited indefinitely,
even after no successor could fit its pinned stage window.

Remedy: current runtimes block the run with `ExecutionDeadlineExceeded` (or
`RunDeadlineExceeded`) at the next continuation once no successor can start and
finish in time. A successor must start by `StageAvailableAt + ScheduleToClose −
StartToClose` (for a 900 s author with a 1020 s stage, 120 s after the stage
became available). Inspect the run and cancel it; nothing was sent or charged.

## Long personal Build stages: execution-time preconditions

These constraints admit a 900 s personal subscription stage only when their
preconditions hold. None is a fixed 300 s limit.
- Drive long stages with the engineering pump, which owns imported remote-git
  runs after admission. An HTTP `/continue` or `/continue/recovery` request ties
  its effect to the caller's bearer, which a personal session limits to 10
  minutes. A run started by `run execute-intent` inline (non-imported) is also
  bound to the CLI's 150 s request.
- Seal explicit `personalBuildBudget` ceilings (for example 900/960/1020). Without
  them the route falls back to the 120/150/180 s pilot ceilings and is refused at
  load.
- Run `provider-refresh` with the Build policy inventory (`--build-policies`), so
  the refresh lead covers the 900 s window. The sender and activation refuse a
  token that expires within `now + timeoutSeconds`.
- Every provider stage must start with at least the route duration left on the
  qualified grant and catalogue. Under a 55-minute grant the last provider stage
  must start within about 40 minutes of the seal. A 12-minute admitted review
  renewal cannot hold a 900 s window.
- The first author must start within `ScheduleToClose − StartToClose` of the seal
  (120 s for 900/1020).
- Lease (910 s), coordination (900 s after clamping) and settlement margins leave
  about 10 s at the full bound. A response that takes the entire 900 s is treated
  as timed out and reconciled conservatively.
- Restart the sender after a route change, and install the rebuilt ingress (910 s
  connection lifetime).
- A Host stop or credential-epoch rotation during a stage cancels it within the
  8 s drain; the request stays uncertain and keeps its assumed ceiling.

## Personal Build author cut off near 300 seconds

Symptom: the sender log shows `Subscription response interrupted: … phase=transport
status=Cancelled elapsedMs≈298500` for an Author stage. The stage stays
`ReviewRequired` with an unresolved request, and its assumed output reservation
is retained.

Cause: the request reached the configured transfer bound. Before the configurable
bound, 300 seconds was the fixed maximum in the managed limits, the native bridge
and the macOS ingress. `Cancelled` means the signed permit deadline ended the send.
It does not show whether the provider received or completed the request, so
never treat the request as unsent.

Remedy: raise the route `timeoutSeconds`, the installed `personalBuildBudget`
ceilings and the Author stages' `startToCloseSeconds` (at most 900 seconds). Then
install a bridge exporting `ox_curl_transfer_revocation_v2` and an ingress built
from the current source, as an ingress-only upgrade. Re-pin both, refresh
catalogue visibility, and rebind the disabled sender. A sender with a longer route
and an older bridge refuses to start. Keep review stages short. Each dispatch
needs remaining grant and credential validity of at least its stage bound. Newer
senders append `receivedBytes=N`, which shows whether any response body had
arrived.

## Personal Build call cancelled just after a catalogue observation

Symptom: a personal Build stage stops with `Subscription response interrupted: …
status=Cancelled` well before its bound. A `dispatch-input` governance record with
outcome Denied follows within about a second of a catalogue observation that
rewrote `personal-subscription-qualification.json`. The stage stays
ReconciliationRequired with `UncertainDispatch` and keeps its assumed output
reservation.

Cause: runtimes before the qualification-refresh correction could read an atomic
receipt renewal as lost authority. A reader that opened the former receipt saw no
remaining link, or a renewal observed after the poll's sampled instant looked like
future evidence. The in-flight watcher then cancelled the call.

Remedy: install a runtime with the correction. The cancelled request was sent, so
never treat it as unsent; it keeps its hold, and no output can be accepted for it
because the sender journals an outcome only with attributable usage. A stage
recovery still obeys the run's sealed `MaximumAttempts` and stage window, so a run
sealed with one attempt per stage cannot retry that stage. Avoid catalogue reads
while a call is in flight when the existing observation already covers its
deadline.

## Admitted imported Build review window

If an adopted author is at Review but its personal grant or undispatched
review deadline has expired, keep dispatch closed. Verify the sealed source,
original admitted grant revision, current qualified route, capacity and
revocation status. A compatible renewal may be submitted through the
administrator `renew-admitted-review` endpoint with a new operation UUID;
it preserves the run and reservations. A conflict response means no renewal
was committed. Do not replay author inference or clear an uncertain review
hold. The installed personal rotation journey passed offline; pilot activation
still requires exact candidate approval.

If a disabled personal sender rebind refuses after a completed Build author
and uncertain review, inspect the pinned mixed-history manifest. The retained
review must be listed by its original operation, dispatch, qualification and
real reconciliation evidence, with its terminally settled author still present.
Preserve all review holds. A failed Host rebind leaves sender authority closed.


For a legacy Build superseded by a typed run, `LegacyStateUnclassified` on
the successor means author adoption is pending. Inspect the predecessor's
sealed source, completed author receipt, retained output and uncertain review
before using the administrator adoption action. A different source digest,
missing output, changed proposal preimage or absent held reservation is a
real refusal. Keep the predecessor and all holds intact; do not start a fresh
author request to clear the state. [Recovery contract](verification/build-lifecycle-phase1a.md#legacy-author-adoption)

## Verified Build cannot prepare a draft

`ArtifactIntegrityError` means the verified candidate or diff could not be
loaded intact from private artifact custody. Preserve the run and its receipts.
Use an independently verified copy of the exact original artifact to reconcile
custody. A regenerated diff requires a new review and verification.

If an approved push or draft creation loses its acknowledgement, inspect the
recorded publication claim and use exact publication reconciliation. The lookup
checks the approved head, base, repository and draft marker before recording a
receipt. A changed target base requires separate disposition under the existing
approval boundary.

On macOS, configure Docker verifier custody in the private installation profile.
The headless Worker refuses Docker paths in Documents, Desktop, Downloads and
iCloud Drive locations that can require interactive file consent. Keep the
original ownership receipts for recovery. Inspect the current verifier result
before continuing after a contained timeout.

If a personal subscription Build is refused for output capacity after
qualification, check both global and selected provider limits and the
qualification operation's recorded usage. Build admission covers up to four
inference requests. Check local compute and concurrency separately for
engine verification.

When a subscription Build reports an uncertain dispatch, correlate the
original dispatch ID with the sender's private log and the scheduler's
recovery record. `transport-start` shows that the sender reached the
transport after consuming the permit. `response-buffered` shows that the
transport returned a response for validation. Use the authenticated
terminal outcome and usage for reconciliation. If those are unavailable,
preserve the original permit and reservations.

For a Sign in with ChatGPT failure, capture the reported stage and numeric HTTP status if present. Callback wait, callback validation, token exchange, signing keys, identity validation, granted permissions and credential persistence are distinct failure stages. Do not copy callback URLs or provider payloads into support evidence. If dynamic registration may already have succeeded remotely, recover the issued client in the intended account before opening another consent flow. An absent local credential file alone cannot clear that condition. If the current Worker retained an issued-client checkpoint, use the original private directory and host for separately authorized reauthorization. The Worker will reuse that client and will require freshly validated identity and consent before activating it. For a verified TLS failure, preserve trust settings and investigate certificate chain and revocation status before another consent attempt. Where the platform cannot establish revocation for a CRL-only issuer, the operator can set `CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD=enabled` so that the Worker reads the issuer's current lists itself. With it enabled, check that this computer can reach the list addresses named in the server and intermediate certificates over HTTP port 80. The optional pinned native OAuth profile verifies a current CRL for each certificate in the applicable chain. [Native OAuth trust configuration](deployment/provider-credential-references.md#chatgpt-oauth-certificate-revocation)

If a reconciled workspace receipt returns HTTP 200 but completed handoff evidence is missing, correlate the read with its durable uncertainty record and recipient authorization under the same request. PostgreSQL finalization uses the configured operation timeout after a successful body handoff. For an installed publication timeout, identify whether the manifest GET or publication POST was waiting before making an effect retry decision. [Workspace response evidence](verification/v06-residual-closure.md#completed-workspace-response-evidence)

For an unavailable selected provider model, check the exact installed model revision, decoded signed gateway payload digest, independently approved qualification pin and UTC expiry. A running Worker fences a qualification after it observes a missing or changed file. Start with the new approved pin after correcting the declaration. A custody 503 can also signal an unavailable selected private envelope or provider epoch. [Model qualification](frontend/v06.1/provider-model-qualification.md) · [Credential references](deployment/provider-credential-references.md)

A machine CLI error with exit 2 and `httpStatus: 0` can originate before any Worker request. Verify the exact command shape and that the installed binary includes the workspace-free command correction. HTTP 403 instead comes from the server for a denied or withdrawn installation read. [CLI verification](frontend/v06.1/installation-evaluation.md#headless-cli-verification)

For a denied installation read, check the deployment identity, linked human principal, exact token scope, operation grant and durable journal. A failed grant-file read or unavailable journal prevents disclosure. For macOS portal browser checks, the integrated native runner allocates canonical private temporary and Firefox application-data directories. [Management contracts](frontend/v06.1/integrated-management.md)

For a V06 registered suite inventory failure, check the exact protected PostgreSQL prerequisite assertion and the retained transition evidence. The overnight package includes the proposed assertion update. A fixture setup refusal under the managed Mac sandbox cannot establish a PostgreSQL test result. Use the consolidated native package on the designated unprivileged verifier. [Verification transition](verification/v06-migration-test-transition.md#overnight-additive-fixtures)

## V06 database and service verification

If a delegated provider read is absent after a policy or membership change,
check the issuing Administrator's active workspace-specific grant and its
activation, the recipient's current membership, and the recorded expiry.
A saved active event can become ineffective when any of these authorities
changes. The Administrator can inspect the current revision and issue a
fresh explicit grant. [Delegation authority](frontend/v06.1/workspace-provider-delegations.md)

A team creation conflict can reflect a changed grant activation, stale
revision or mismatched replay input. Read the current creation grant in
`platform capabilities` and keep the original operation and command after
an uncertain response. Check `workspace list` for a confirmed visible
workspace before issuing a new operation after a grant change.
[Team creation recovery](frontend/v06.1/team-workspace-creation.md)

When a configured self-identity request returns HTTP 503, check whether the
deployment declares a governance deployment ID or composes a scheduler store.
Those profiles require acknowledgment from the existing security-decision
journal before returning identity bytes. Check journal readiness and verify a
current bearer on retry. For installation reads after a TLS epoch cutover,
use the Worker serving the newly approved epoch. A request admitted on the
old connection can be denied before its body is written. An unconfirmed delivery records a possible local HTTP
handoff under its original request ID. [Identity verification and limits](verification/v06-self-identity-disclosure.md)

If the isolated T05 exact-approval preflight stalls before any API
response, check the fixture's host builder and use private canonical
scratch with `DOTNET_USE_POLLING_FILE_WATCHER=1`, already selected by
the registered macOS verifier. The concurrently retained original
fixture still requires exact migration suffix approval.
[Diagnostic and preflight scope](verification/v06-overnight.md#exact-approval-diagnosis)

For the additive V06 authority fixture, the legacy connection must use its supported options. When the fixture revokes journal INSERT, the portable runtime rejects checkout before the application write and reports a sanitized failure without SQLSTATE. The legacy write still requires `42501`. [Evidence and unapplied corrections](verification/v06-implementation-closure.md#authority-fixture-findings)

A protected test expecting fourteen migrations detects the new catalog tip. Check the exact proposed fixture updates before changing any expectation. A missing IPC inspection capability prevents native PostgreSQL qualification. A nonprivate state directory prevents worker readiness; use the designated service identity and private umask on POSIX. [Failures, remedies and exact native verification](implementation/milestone-v06.md#failures-and-remaining-gates)

Windows SCM error 1069 can indicate a missing scoped service logon right. The older stock harness failed when a restricted SSH network token could not query WMI. The corrected script reads SCM and registry metadata. Its listener fixture also sets the verifier’s explicit SID on Python-created temporary state before any grants are written. If the pinned `dotnet --info` still fails with an SCM access error, use the file-based native SDK under the verifier. [Windows prerequisites and failure evidence](verification/v06-windows-x64.md)

On a fresh Windows guest, a registry `ProductName` of “Windows 10 Pro” can coexist with Windows 11. Use the supervisor’s native CIM OS caption, build and processor architecture alongside the verifier’s SDK RID. If the default PowerShell policy rejects a trusted local supervisor or verifier script, use `-ExecutionPolicy RemoteSigned` for that process and keep machine policy intact. If a new verifier has no registered profile, validate SSH configuration syntax, preserve the administrator rules and use a verifier-specific absolute authorized-key path. Verify login and the permitted forward under the actual restricted identity. [Windows ARM64 preparation evidence](verification/v06-windows-arm64.md)

The single-account S3 custody harness uses exit 4 for inconclusive Object Lock attribution. A generic live denial leaves the cause unresolved even when IAM identity-policy simulation allows the exact-object action. Consult the retained evidence for the exact-version integrity and recovery outcomes. [S3 custody evidence](deployment/v06-s3-custody-verification.md#recorded-single-account-outcomes)

For a slow workspace status or question request, identify the storage adapter and endpoint first. PostgreSQL reads one run for exact status and pages addressed open jobs for questions. Run history and run lists still read a complete snapshot. An expired source checkpoint, disabled membership or changed assignment can hide a run or question. Validate current authority before investigating SQL latency. [Read contracts and focused checks](implementation/milestone-v04-1.md#scoped-workspace-client-reads)

If database-backed Windows SCM startup refuses the database credential, verify that the selected private NTFS directory and realm filename match the service configuration. Inspect effective ACLs and ownership as the restricted service account. Writable or redirected ancestors, exposed files, multiple hard links, malformed or oversized input, and multiple configured sources must fail. For a local NuGet HTTP cache permission error, direct `NUGET_HTTP_CACHE_PATH` to an owned disposable directory and keep package vulnerability auditing enabled. [Database-backed SCM](deployment/windows-native-qualification.md#database-backed-scm-follow-up)

A reachable `user/<uid>` launchd domain can refuse default-session bootstrap with exit 5 and still execute an explicit Background LaunchAgent. Check the probe's session-specific result. The passing minimal probe verifies registration, a marker and cleanup. Full Worker lifecycle additionally requires the approved protected fixture and unprivileged normal terminal. [Mac native procedure](verification/v06-batch2-continuation.md#reference-mac)

If the Windows executable check refuses startup, check the native OpenSSH image and known-hosts digests, dedicated adapter address and subnet, guest policy, rootless daemon ID and cgroup delegation, local image and durable broker receipt. Preserve incomplete ownership evidence and use the exact guest recovery procedure. A container prefix or process ID conveys no cleanup authority. The native cutoff adapter refuses invalid manifests, updates to an existing package, and restoring over populated staging. Keep the original and failed target isolated while resolving mismatched artifacts. [Windows executor](deployment/windows-native-qualification.md#isolated-executable-build) · [Cutoff and guest recovery](deployment/recovery.md#windows-cutoff-upgrade-and-rollback)

## Hosted acceptance and remote integrity

The six native portable jobs passed on the P candidate. A failed
`actions/create-github-app-token` step reporting an empty `client-id` means the
trusted-integrity App is not configured in that workflow context. It occurs before
candidate integrity evaluation. Follow the operator-only H activation procedure;
do not invent an approval, supply secrets to candidate jobs or bypass the gate.

The pinned checkout action warns about Node.js 20 while GitHub executes it with
Node.js 24. This is separate from compiler warnings (zero in P acceptance).
Changing the protected workflow pin requires exact approval. Windows mounted-file
runtime skips are expected only alongside passing unsupported-backend denial.
[Exact run evidence](verification/milestone-p-closure.md).



## Personal local startup and privilege

For the approved V09 target, inspect the selected account and installation, its protected session path and its exact local listener trust when transparent access fails. Never repair a failure by enabling anonymous loopback access or running the Worker as administrator. If a system operation genuinely requires elevation and safe delegation is unavailable, stop and use the documented exact owner operation. Historical V07 prompt diagnostics apply only to their tested packages. [ADR 0049](adr/0049-local-first-personal-identity-and-on-demand-privilege-elevation.md)

If a disabled sender rebind refuses mixed history, preserve the cold backup and
verify the Host revision and its selected receiver. Older Hosts could reject
valid lowercase author recovery permit digests. Keep the stored permit and
qualification evidence intact. [Quarantined installation procedure](deployment/dedicated-provider-sender.md#upgrading-a-quarantined-installation)

If the rebind refuses with "Sender authority was not verified" after a Build run
ended Rejected or Cancelled, Hosts before the terminal-run correction did not
recognize finished runs. Keep the sender disabled and the cold backup intact.
Upgrade the Host, then rerun the rebind. The current Host still refuses when any
stage of that run is unsettled or holding, or when the run itself holds a
reservation, settlement or draft intent. Reconcile those first; never edit the
history.

If the rebind refuses after Confluxor blocked a Build run with
ExecutionDeadlineExceeded or RunDeadlineExceeded before any stage started,
cancel the run with `run cancel TASK RUN` while only admission is open. The
current Host then accepts the cancelled, terminally confirmed job during the
rebind; Hosts before the blocked-run correction did not. A blocked run whose job
is still Queued still refuses, as does one with any stage job, claim,
reservation, settlement or draft intent.

If a personal Build request was cut off (the sender log shows the response
interrupted with status Cancelled) and `recovery resolve` answers Conflict,
the outcome is unknown and stays counted at its assumed ceiling. Before
rotating the sender, run `source sync` and `run cancel TASK RUN` while the issue
text is still the one the run was sealed with. After an issue edit, the
cancellation answers Not Found. The current Host then accepts the cancelled run
during the rebind; Hosts before the unresolved-request correction did not. A run
whose job is still Queued still refuses, as does any other live or holding
stage or any unrelated unsettled operation.

## Onboarding

| Symptom | Action |
| --- | --- |
| Bootstrap reports that automatic installation requires native Apple Silicon macOS | The current script accepts Darwin ARM64 only. Use manual SDK/Python setup for other targets; six native portable targets have P acceptance. The ARM64 bootstrap remains intentionally specific. [Installation targets](installation.md#installation-targets) |
| Bootstrap passes but a new command still resolves to the wrong .NET or PostgreSQL version | Bootstrap changes PATH in its own process. Apply the applicable versioned Homebrew PATH entries in your shell, then run `bash scripts/doctor.sh --offline`. [PATH setup](installation.md#path-setup) |
| Offline diagnostics fail on Python | Put Python 3.9 or later on PATH as `python3`. Check the same terminal you plan to use for verification. [Dependencies](installation.md#prerequisites) |
| The full doctor fails before database or Codex setup | The full mode probes the local PostgreSQL listener and Codex login status. Use `bash scripts/doctor.sh --offline` for the offline workflow. [Database integration](installation.md#database-integration) |
| Milestone live preflight rejects a fresh test database | Confirm that migration 1 is already applied. The migrator applies the pending catalog when the operator authorises a fresh test migration. [Fresh cluster steps](installation.md#fresh-dedicated-cluster) |

| Symptom | Check or recovery |
| --- | --- |
| A downloaded script returns permission denied | Use `bash scripts/bootstrap.sh` from the checkout or pass its full path. |
| Codex, Homebrew or PostgreSQL 17 is missing in a fresh terminal | Open a new login shell after setting PATH as shown in [installation](installation.md). If multiple installations exist, confirm `codex --version`, `psql --version` and `pg_isready --version` resolve to the intended executables. |
| .NET 11 is installed but the build reports an SDK selection error | Run `dotnet --list-sdks` and `dotnet --version` from the checkout. Install a compatible .NET 10.0 SDK alongside the other SDK and confirm it is reachable from the same host or is first on PATH. Keep [global.json](../global.json) in place. |
| Doctor reports a Codex authentication failure | Confirm the selected CLI has an active ChatGPT login. The doctor expects the CLI’s ChatGPT status marker and suppresses raw output. A CLI version that changes the marker requires a compatibility review. |
| Doctor reports PostgreSQL is unavailable | Check that the local service is running and listening on `127.0.0.1:5432`. The readiness probe checks acceptance only. It supplies no password and does not test application login, schema, or the server’s major version. A sandbox may block loopback connections. |
| MSBuild cannot start worker sockets in a sandbox | Run `bash scripts/verify.sh`. It uses one MSBuild node, disables persistent build servers and disables shared compilation. Keep the execution sandbox enabled. |
| NuGet sources or vulnerability feeds are unreachable | Use a permitted environment with feed access or existing caches. Record any restore or audit limitation. Keep NuGet auditing enabled. The fixture harness avoids a separate test-framework dependency, while application package references still need restore. |
| Npgsql restore reports `NU1301` before the solution builds | The solution requires the exact Npgsql 10.0.4 package. Repeat verification from an environment with access to the configured NuGet package and advisory feeds. [Phase 8.3.1 evidence](verification/phase-08.3.1.md) |
| Tests return exit 0 with no cases reported | Use `bash scripts/verify.sh` and check for individual test passes and the harness summary. Restore and build success alone supply no test evidence. |
| A small live prompt consumes substantial capacity | A historical trivial smoke test used roughly 20,000 input tokens. Budget for agent startup overhead and avoid replaying full implementation prompts to check progress. |
| External tool isolation is required for live Codex verification | Phase 6.12 execution skips user config, requests ephemeral sessions and disables selected features and native web search. Complete MCP and tool isolation remains unverified. Use a boundary with independently verified enforcement whenever isolation is required. [Smoke-test safety boundaries](implementation/06-live-verification.md#safety-boundaries-and-acceptance-criteria) |
| The smoke test reports incomplete or unavailable tool event coverage | Check the execution status, CLI version and whether stdout reached a clean turn completion. Interruption, unknown event types and unmatched tool items can leave partial evidence. Zero observed items carries no assurance about unreported activity. [Codex execution telemetry](providers/codex.md#agent-execution) |
| Agent execution returns `PolicyUnavailable` | The adapter found project-local rule files in the workspace ancestry or could not inspect the rule paths. Skipping user config can suppress the saved trust grant that loads project rules. Use a separately approved execution path that verifies those rules are active. [Codex execution controls](providers/codex.md#agent-execution) |
| Provider acquisition fails or registry shutdown waits | Check the exact case of the registered identifier and its enablement. An enabled entry can still fail runtime initialisation. Review the failure before acquiring again. During shutdown, check that the factory observes its cancellation token and releases partial resources. [Registry lifecycle](implementation/07.2-provider-registry.md#acquisition-and-shutdown) |
| Static execution policy denies a registered provider | Check the reason code and capability fields, then check explicit caller grants and the provider's verified controls. Sandbox support and telemetry do not prove path confinement or tool prevention. Human approval cannot resolve a hard denial. [Policy decision flow](implementation/07.3-execution-policy.md#decision-flow) |
| Budget preflight denies or defers a subscription request | Check the explicit subscription grant, quota observation age and required bucket identity, windows and spend-control evidence. Refresh the snapshot after a reported reset. A missing reset leaves reconsideration open. Codex cannot meet a hard no-credit requirement with its current verified capabilities. [Subscription evidence](implementation/07.4-budget-policy.md#subscription-evidence) |
| A monetary budget decision denies despite a positive balance | Check the separate monetary grant, explicit ceiling, cost estimate and every applicable scope's remaining amount and currency. Paid fallback requires its own grant. [Monetary scopes](implementation/07.4-budget-policy.md#monetary-scopes-and-precedence) |
| The coordinator returns `RuntimeEvidenceUnavailable` | Inspect the failed lifecycle stage and final budget reason if present. Subscription checks require a source-recorded observation time, current windows and all policy-required quota evidence. Codex explicit reads record local transport receipt. Cached reads and sparse notifications leave inherited quota evidence at its prior age. [Coordinator lifecycle](implementation/07.5-execution-coordinator.md#lifecycle-and-precedence) |
| Coordinated Codex smoke execution returns `CapabilityIncompatible` with `BlocksFilesystemRead` | The production adapter supports sandboxed agent execution. Its descriptor has no confirmed preventive filesystem-read block, and complete tool isolation remains unverified. The coordinator denies the request before acquisition. [Phase 7.6 live compatibility](implementation/07.6-codex-coordinator.md#live-eligibility) |
| Coordinated Codex execution returns `PolicyBindingUnsupported` for a workspace or exact path scope | Codex lacks the policy-bound interface required to apply the per-request scope. A workspace root limits granted exact paths. A sandbox mode and lexical validation provide no verified containment. The strict smoke request serves as an offline regression and is ineligible for live connectivity verification. [Scope and eligibility](implementation/07.7.2-policy-clarification.md#scope-expressibility) |
| Provider execution succeeds but the smoke result is rejected | Inspect `ResultValidation` and `PostExecutionQuotaDiscovery`. Acceptance requires the sentinel, completed tool telemetry with zero observed items, token accounting and a fresh post-execution quota observation. The reported provider status stays separate. [Acceptance and evidence](implementation/07.6-codex-coordinator.md#acceptance-and-evidence) |
| The coordinator returns `MonetaryEnforcementUnavailable` | The proposal passed monetary preflight. Dispatch requires future atomic reservations and reconciliation. [Funding and acceptance](implementation/07.5-execution-coordinator.md#funding-and-acceptance) |
| A delegated provider dispatch is denied after a workspace change | Inspect the current restriction, member revision, source and dispatch record. A committed withdrawal closes later handoffs. If an adapter already started, inspect retained exposure and the original dispatch receipt before considering another job. [Delegated handoff](frontend/v06.1/workspace-provider-policy.md#runtime-and-storage) |
| A coordinated request times out while the provider remains active | Check the failed lifecycle stage and the provider cancellation contract. The deadline bounds the coordinator wait. Registry shutdown drains active provider operations and may still wait for them. [Deadlines and cancellation](implementation/07.5-execution-coordinator.md#deadlines-and-cancellation) |
| Local PostgreSQL accepts connections with trust authentication | Keep operational and financial data out of the cluster until the applicable rules enforce SCRAM-SHA-256 and runtime grants are verified. Prepare recovery first and follow the explicit hardening procedure. [PostgreSQL runbook](../scripts/postgresql/README.md) |
| HBA rules, roles or database ACLs differ from the supported state | Preserve the configuration and review drift. Existing stock empty databases require explicit adoption. Existing manual backups may have a different format and retain their original rollback instructions. [Existing state](../scripts/postgresql/README.md#reproduce-the-setup) |
| PostgreSQL hardening or reload could not be confirmed | Use the protected rollback integrity check and review the active authentication state. Restoring the original file enables trust. Keep workloads stopped until hardened rules are confirmed. [Recovery procedure](../scripts/postgresql/README.md#partial-failure-and-rollback) |
| Keychain access or PostgreSQL credential provisioning stops | Verify the intended unlocked default Keychain and the helper ACL. If writes may have happened, preserve both stores and reconcile before retrying. [Partial-failure procedure](../scripts/postgresql/README.md#partial-failure-and-rollback) |
| Security verification asks for empty databases after migration | Use `bash scripts/postgresql/verify-security.sh --mode operational`. Default provisioning mode requires empty databases. This lifecycle preflight failure alone provides no evidence of a compromise. [Verification modes](../scripts/postgresql/README.md#security-verification-modes) |
| Operational verification rejects an enabled DDL event trigger | Review triggers for schema and table creation with the database administrator. The verifier stops before retrieving credentials or running its DDL probes. [Operational preflight](implementation/08.3.4-live-verification.md#verification-flow) |
| Operational verification reports probe residue or changed catalog metadata | Preserve the database state and review concurrent schema or privilege activity in the maintenance window. A probe residue failure identifies the affected database and refers to that invocation's generated probe names. The verifier performs no cleanup of persistent objects. [Evidence scope](implementation/08.3.4-live-verification.md#verification-flow) |
| A negative security check returns a connection failure | A timeout, refused connection, unexpected locale or client error is a failed check. Confirm the service, both loopback listeners and the English-message prerequisite before repeating the verifier. [Verification scope](verification/phase-08.2.md) |
| PostgreSQL 17.12 reports `WARNING: password file "/dev/null" is not a plain file` | This warning caused live operational verification to stop before assertions even though administrative SQL exited 0. The corrected scripts create an empty mode `0600` regular file in a private temporary directory and use it for both administrative SQL and libpq probes. Strict stderr validation remains in effect. The operator verified the correction live and reached all 48 operational assertions on the next run. [Verification evidence](verification/phase-08.3-live.md) |
| PostgreSQL connection configuration fails validation | Compare the purpose, database and login with the supported pairs. Supply that login's password externally. For the local TLS-disabled server, explicitly select `DisableOnLoopback`. For `VerifyFull`, provision a trusted certificate that matches the configured hostname. Check the aggregate role connection budget when tuning pools. [Connection configuration](implementation/08.3.1-npgsql-infrastructure.md) |

| Operational verification fails all four Swift Keychain retrievals | The operator previously authenticated with the existing credentials after native retrieval. The helper's exact compatibility failure is unconfirmed. Run the authorised verifier with explicit native retrieval in the interactive service owner's macOS session. An item must match its documented service and account. Preserve the existing credentials and ACLs while investigating. [Native retrieval](../scripts/postgresql/README.md#native-keychain-retrieval) |
| Native Keychain retrieval fails in Milestone A | Use the fixed classification on the failed assertion. For a timeout or access restriction, check the interactive service owner's session, the Keychain lock state and any prompt. For an unavailable item, check the exact service and account and the active search list. Preserve existing items and record only sanitised results. Independent checks retrieved and authenticated all four credentials after the failed acceptance run. The original failure mechanism remains unconfirmed. [Native retrieval](../scripts/postgresql/README.md#native-keychain-retrieval) |
| Milestone A reports a failed repository check | Use the operation, category and allowlisted SQLSTATE in the diagnostic. Preserve the local sanitised report and verify migration history, checksums, fixture cleanup and production metadata before repeating the command. If it reports an uncertain commit or cleanup, reconcile the database state first. [Operator acceptance](../scripts/postgresql/README.md#milestone-a-live-acceptance) |
| `repository_roundtrip` reports `CreateExecutionAsync` with PostgreSQL `42804` | Confirm the verifier builds the repository code with the corrected six-parameter binding. The earlier insert supplied `timestamptz` for the `smallint` mode column after omitting the provider parameter. Use the existing immutable migrations and the operator acceptance command. [Binding correction](verification/milestone-a.md#execution-creation-binding-correction) |
| Permission denied opening the protected PostgreSQL operator lock | The harness stops before connecting to PostgreSQL or retrieving credentials. Run the documented acceptance command from the interactive PostgreSQL service-owner session. [Operator acceptance](../scripts/postgresql/README.md#milestone-a-live-acceptance) |
| The coordinator reports `PersistenceConflict` or `Unconfirmed` | Use the original invocation UUID to inspect durable state. A durable start records intent and may precede an externally accepted request. Keep the execution and attempt identities for reconciliation. Starting a separate invocation requires a deliberate decision. [Coordinator persistence](implementation/08-milestone-a.md#coordinator-integration) |
| Milestone live acceptance stops or leaves a fixture | Retain the sanitised report and the synthetic fixture identifier. If migration or cleanup acknowledgement is missing, inspect test migration history and the exact fixture scope before another mutation. [Live acceptance](../scripts/postgresql/README.md#milestone-a-live-acceptance) |

[PostgreSQL readiness semantics](https://www.postgresql.org/docs/17/app-pg-isready.html) and [.NET build options](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-build).

For V06 native lifecycle evidence, a successful `launchctl bootout` followed by an immediate registered result can reach the disposal assertion. Keep GUI/default and user/Background receipts separate. Report the exact cleanup classification before changing the supervisor configuration. For recovered workspace startup, verify both independent authority documents, all closed effect controls and the exact cutoff association. [Batch 3 evidence and recovery checks](verification/v06-product-batch3.md)

## Worker startup

The worker logs a heartbeat. Use the static probe to check typed provider
and database settings. [Current configuration](configuration.md#worker-and-provider-enablement) ·
[CLI tools](installation.md#diagnostics-and-current-cli-tools)

| Probe symptom | Check |
| --- | --- |
| The SDK cannot write its file-based app cache | Use `python3 -I -B scripts/check-portable.py check` or its Windows equivalent. It builds the portable SDK project with temporary build outputs. |
| Configuration fails with an unknown, incomplete or duplicate setting | Compare the file with the current examples. Credential values belong in the selected backend. |
| The PostgreSQL identity has no supported lineage | Select `legacy` for an existing installation, or explicitly set `database.lineage` to `portableV1` for a fresh Confluxor or custom map. [Transition plan](deployment/orchestrix-identifier-transition.md) |
| Portable migration reports an identity or infrastructure error | Check the database and authenticated login, owner NOLOGIN, effective membership, ACLs, absence of partial provisioning and expected history. Examine uncertain outcomes with `status` before retrying. [Portable database procedure](deployment/portable-postgresql.md) |
| Mounted credential unavailable | Check the configured purpose and basename, direct path, ownership, link count, 0400/0600 mode and the filesystem and ACL requirements. Use an explicitly configured supported backend on Windows. [Credential configuration](configuration.md#postgresql) |
| NuGet reports `NU1900` | Package content came from the local cache. The advisory endpoint could not be reached. Re-run the audited build in an authorised environment with access to the configured feed before release. |

In the restricted verification sandbox, the worker produced no logs with default configuration reload. A process-local .NET host setting allowed startup and a clean shutdown. Use it for a heartbeat check if the same symptom occurs.

```bash
DOTNET_hostBuilder__reloadConfigOnChange=false \
  dotnet run --project src/Confluxor.Worker --no-build --no-launch-profile
```

## PostgreSQL migration CLI

| Symptom | Check or recovery |
| --- | --- |
| The CLI returns `InvalidRequest` or an authorisation error | Select one environment. Apply requires `--allow-migration`, and production apply also requires `--allow-production`. |
| Credential input or authentication fails | Supply the selected migration login's credential via the trusted redirected-input mechanism. Check the selected environment and active SCRAM policy without printing the credential or raw driver diagnostics. |
| Status reports `Uninitialised` | The metadata schema is absent. Only an authorised apply can bootstrap it. |
| Status or apply returns `UnexpectedInfrastructure` or `Drift` | Preserve the current state and compare the metadata signature, grants and recorded migration prefix with the trusted build. Use reviewed reconciliation before apply. |
| The runner times out waiting for its lock | Check the `cleanupUncertain` flag. If set, confirm that the former migration backend has ended or released the lock before another apply. For acknowledged contention, check for a concurrent migrator or another authorised holder of the reserved lock. |
| Apply returns `UncertainCommit` or `CleanupUncertain` | Confirm that the former session has ended or released the lock. Use read-only inspection with the same build and reconcile history and schema effects before another apply. |
| Migration 1 is pending but an application schema already exists | Apply will fail on the duplicate schema. Preserve the existing objects and compare their provenance, ownership and ACLs with the history under authorised administrative access. Bootstrap may already have committed an empty history. Resolve the conflict through a reviewed recovery before retrying. [Initial schemas](implementation/08.3.3-initial-schemas.md) |
| Migration 1 reports an execution failure on a clean target | Have an authorised operator check the database and effective owner mapping, the owner's NOLOGIN attribute, the matching runtime role, and the owner's default schema ACLs. The CLI exposes a sanitised error and failed migration ID. [Security architecture](architecture/database-security.md#application-schema-privileges) |

[Migration CLI and recovery](implementation/08.3.2-migration-infrastructure.md)

## Test integrity

A protected-change result lists the old and new object and file mode. Compare
the proposed change with trusted main and preserve the original test contract.
Use the operator review procedure for approved changes. If main moved since
the workflow was queued, dispatch the trusted workflow from current main.
[Governance procedure](governance.md#trusted-evaluation-and-exact-approval)

## Source recovery and runner safety

If remote source capture takes longer than the normal CLI header window,
allow the bounded capture command to finish. On an uncertain response, read
the original operation and source seal before any further request. If the
source seal exists and the personal Build execution window has expired, see
[sealed intent recovery](deployment/personal-managed-engineering.md#recover-an-expired-execution-window-for-a-sealed-intent).

Source restoration and the protected runner correction were explicitly approved
and are applied. Do not request those approvals again or replay restoration over
existing files. Both Python portable runners use
`tools/ConfluxorHost/projects/PortableEntryPoint.csproj` with disposable outputs;
do not run `dotnet project convert` against checkout sources. Historical conversion
commands and diagnostics are evidence only.

The initial isolated recovery run put mounted-secret fixtures under world-writable
`/private/tmp` and the secure reader refused them. The unchanged source passed
under the native private temporary directory. Preserve permission checks and
existing assertions; choose a trusted temporary ancestry for later authorised runs.
The earlier SDK deletion mechanism and independent final P.2 test hash remain
unconfirmed. [Recovery provenance and next verification](project-context.md#recovery-and-governance-evidence)

## P publication and interactive Keychain verification

A .NET file-app error writing `build-start.cache` under the user's Library is a
filesystem-sandbox denial before the reader runs. Use the normal tool approval
mechanism for the already authorised test-only command; do not bypass sandboxing
or convert checkout source. Both test-purpose reads subsequently passed with the
unchanged reader. A generic unavailable message alone cannot distinguish a missing
item, denied interaction, process error or timeout. Earlier timeouts remain
unexplained. If macOS requires access, the operator chooses one-time Allow; never
automate the dialog, change ACLs or choose Always Allow.

GitHub CLI can report an invalid token when its sandbox cannot reach GitHub;
a network-approved read succeeded here. Billing usage separately returned 404
and explicitly required the `user` scope. Do not refresh scopes or change billing
to work around that restriction. Use operator-provided remaining capacity or an
existing authenticated billing session before CI. A passing regression does not
resolve protected-file admission. [Current acceptance and retained limits](verification/milestone-p-closure.md).

## B scheduling

- `MissingCapacity` after a window expires requires a newly configured explicit
  window; do not invent a quota reset or remove a historical constraint.
- `ReconciliationRequired` retains uncertain capacity. Inspect the stable job and
  dispatch identity and provide attributable numerical evidence. Replaying a
  dispatch acknowledgement never grants permission to invoke again.
- A completed accounting job may have a denied or failed execution outcome.
  Inspect its linked execution record. Unknown use is not zero use.
- The exact B migration catalog patch is approved and applied. Any further
  protected change still requires its own exact approval; preserve historical
  audit output independently of regression counts. [Current verification gate](verification/milestone-b.md)
- NuGet audit NU1900 from restricted network access is not a clean audited build.
  Use the normal sandbox approval path to reach the configured feed and retain
  both attempts; never disable auditing as a workaround.

## Planned team workflow diagnostics

For a future run waiting on clarification, inspect the checkpoint, missing
evidence, revision and eligible owner through the shared API. Resolve stale
or partial answers against the current revision. If the owner is unavailable,
an authorised operator records reassignment. If dispatch or publication may
have occurred, reconcile through the existing operation identity before
retrying. Missing usage stays unresolved and may retain a hold. For T08,
inspect cohort maturity, missing links and metering coverage before
interpreting a suppressed or incomplete rate.
[State transitions](team-platform/spec.md#what-happens-when-information-is-missing)

## Draft loopback chat

If static composition rejects the registration, check the exact
`/v1/chat/completions` path, literal loopback address, local resource policy and
operator isolation confirmation. If coordination reports provider unavailable,
check that the intended listener serves HTTP 200 at `/v1/models` in the same
network namespace. A redirect is a failure. Invalid output can indicate
streaming, a tool result, truncation or an incompatible wire response. For
absent usage, check the runtime's reported inclusive prompt and completion
counters. Review uncertain dispatch before resubmitting after cancellation or
a timeout. [Scope and limitations](implementation/milestone-c.md)

## Local context library draft

If a granted file is unavailable, check its exact relative spelling, physical
root and ancestors, file permissions, UTF-8 encoding and size. macOS temporary
paths may need their physical `/private` spelling. Preserve the deployment's
stable snapshot guarantee. An empty result can also reflect freshness or
search filtering, or a byte limit too small for the first Unicode scalar.
A denied promotion requires a matching trusted review of the exact scoped
summary and valid observation, verification and review times.
[Local context behaviour](implementation/milestone-d.md#retrieval-behaviour)

## Managed tools draft

For `Denied`, check the task's exact operation and case-sensitive target grant.
For `Unsupported`, check the operation's access envelope. For `Unavailable`,
check the trusted text projection for the granted key. Strict coordinated
Codex denial indicates missing preventive capabilities or policy binding.
[Managed tool policy and delegated evidence](implementation/milestone-e.md)

## Advisory routing and synthetic verification

When no route is proposed, inspect the assessment's eligibility reason
first. Eligible routes need fresh reviewed observations for every fixture
in the selected comparison version. A zero score margin records an
ordinal tie break within the selected funding group. An escalated synthetic
workflow needs review of its fixture, verifier version and typed check
outcome. A participant's success claim supplies no verification evidence.
[Milestone F decision and receipt fields](implementation/milestone-f.md)

## Management candidate startup and readiness

For an unready or unavailable candidate, check the explicit management mode,
dedicated service identity, chosen credential backend, token framing, TLS
files and permissions, local state directory and configured port. Use the
literal loopback URL and a client that trusts the configured certificate.
The service emits a generic startup failure so credential and path details
stay private. A liveness success with readiness failure can indicate stopped
admission after a write error. Inspect disk availability and state permissions
locally. Preserve the snapshot when diagnosing restart and retry a submission
with the original UUID if its acknowledgement was uncertain. A 429 means the
state directory has reached its configured task capacity.

[Configuration](configuration.md#management-draft) ·
[Lifecycle and recovery](implementation/milestone-g.md)

## H private release preparation

If the receipt guard exits 1, compare the independently recorded base,
head, merge, PR and publisher IDs with the sanitized receipt. Check for
duplicate names or fields, missing runs, stale results and non-success
conclusions. An old successful check is insufficient after review or
candidate changes. Keep merge paused and use the trusted re-evaluation
procedure. [Governance proposal](governance.md#h-activation-review-proposal)

If the queue benchmark rejects its state path, use an existing canonical
local scratch directory under trusted parents. G denies Windows management
state. Storage failures or missing timing rows invalidate the sample set.
Keep the run context privately and investigate permissions, available
space and filesystem behavior before retrying. [Recovery](deployment/recovery.md)


## Management telemetry draft

| Symptom | Check |
| --- | --- |
| Task telemetry action is absent | The candidate route requires both explicit telemetry settings under `manage`. Confirm the server is running the I candidate and check the documented settings. |
| A task exists with no retained observations | Check whether normal authenticated task status or submission has observed it in this process. Restart, expiry and journal capacity can all produce gaps. |
| The task shows completed with no queued observation | G samples status on authenticated requests. Fast completion can occur between samples. |
| Drift or an alert reports insufficient data | Inspect the exact cohort, fixture coverage, window and retention settings. Keep an active alert open while evidence is missing. |

[Implementation limits](implementation/milestone-i.md) ·
[Management telemetry settings](configuration.md#management-telemetry-draft)

## CORE clarification draft

If identity succeeds but question routes are unavailable, check that the
clarification database profile is enabled and its forward migration was applied
under the separate migration role. On an open question, fetch the current
version before submitting an answer. An out-of-date version or a revoked
delegate cannot resume the job. A sufficient answer still requires verified
capacity. Keep ambiguous dispatches in the B reconciliation flow.
[CORE setup and acceptance gates](implementation/milestone-core.md)


## Workspace identity draft

- A workspace 401 calls for checking the configured issuer, API audience, token
  type, client, scopes and key pins. Inspect the crypto status, and keep bearer
  contents out of logs and support exchanges.
- A workspace 404 can indicate a disabled, absent or inaccessible membership.
  Review history through an active admin in that workspace. A 409 calls for
  reading the current revision before retrying.
- If the CLI cannot bind the loopback callback, verify the registered redirect
  path and port, local port availability and host listener permissions.
- A held pre-dispatch lease expires through B recovery. If the membership
  revision changed, use a fresh authorised admission. Reconcile any uncertain
  dispatch before retrying. [T01 operational details](implementation/milestone-t01.md)

## Work source sync (T02 draft)

A sync response with `more=true` requires another sync call for that
container. After HTTP 429, wait for `Retry-After` and retry the same
container. If a response was lost, inspect the source status and continue
from the stored cursor. The server resumes its stored scan type until the
cursor finishes or expires.

An unavailable or stale backlog item is blocked from owner-dependent work.
Confirm the configured service grant and complete a full reconciliation.
Review `Unmapped`, `Ambiguous` or `Conflict` in the workspace administrator's
backlog. Verify the provider's immutable account ID against the canonical
member before linking or explicitly assigning the task. For a conflict, clear
or align the local assignment with current verified source ownership.

A local assignment is bound to the issue revision it confirmed. When the issue
text changes, the task reports `Conflict` with no owner. The run intent then
refuses, and an operator procedure reports that the task owner is not a
principal of the Build profile. After reviewing the new text, the workspace
administrator re-confirms the same owner against the current backlog revision
with `task assign TASK REVISION OWNER`. Read the revision with `task show TASK`.

[T02 configuration](configuration.md#work-sources-t02-draft)

### Draft T03 allowance admission

For a pilot workspace, check that the requester has an active membership and
pilot grant. A missing or expired quote, an unconfirmed provider bound, and
insufficient allowance or hard-ceiling headroom can each stop admission.
Use scoped activity reporting to inspect balances and reconcile unresolved
usage before retrying after a lost provider response.

## T04 workflow refusals

An unavailable Build backend, unapproved containment, an unsupported check
or incompatible revision pin stops the Build path. Check the trusted
launcher configuration, image digest, current task and base revisions,
and B allowance before continuing. A failed or incomplete candidate check
remains visible in the review bundle. After an uncertain interruption,
confirm old container cleanup and wait for B to recover the expired lease
before retrying. [T04 verification](implementation/milestone-t04.md#integration-verification)

## T05 reflection-disabled JSON

A file-app error at `DraftReviewManifest.Seal()` means the serializer was asked
to infer metadata while reflection defaults were disabled. The compatibility
repair supplies generated metadata for the affected digest, candidate, publisher
and scheduling paths. Do not enable reflection globally, disable AOT or change
approved digest versions to work around it. The two T05 HTTP/round-trip fixtures
also needed explicit JSON handling; their changes were authorized and applied.
See [the verification receipt](verification/t05-serialization.md).

On macOS, resolve temporary-directory symlinks before creating a standalone SDK
project. Mixed `/var` and `/private/var` paths caused missing transitive project
references in the new independent harness; `Path.resolve()` corrected it.

## T05 unresolved publication and portable migration validation

A persisted claim with no matching PR is uncertain, not safe to retry. Follow the
[read-only recovery procedure](implementation/milestone-t05.md#claim-exists-but-no-matching-pull-request-is-visible).
Expired authority or changed pins may block receipt recovery; do not delete the claim.

Portable migration 1009 previously failed the infrastructure boundary because its
nineteenth table was absent from the validator's count case. The validator now expects
19 tables at that version and still rejects extra tables. Migration SQL is unchanged.
A source-local Git URL rewrite previously redirected publication; isolated Git metadata
now ignores source configuration. Unsupported symbolic/shared review layouts fail closed.

## T06 optional client issues

The optional team portal requires the configured loopback HTTPS origin and an exact
`/team/callback` registration. Wrong callback origin fails startup. Failed issuer CORS,
PKCE support, client/resource allowlisting or popup support fails sign-in; do not bypass
TLS, issuer pins or crypto requirements. Live tenant acceptance remains separate.

Client session data is ephemeral. After logout, expiry or revocation, sign in again and
select the workspace. A late response from the former workspace is discarded. A409
requires fresh review/version data. A503 publication result is uncertain: use the T05
claim recovery runbook and do not blindly repeat publication. CLI machine approval is
intentionally unavailable; publication still requires a separately recorded human intent.

Credit bodies are bounded to4096 bytes. The legacy credit route and versioned client
route explicitly enable only their request body under the management host's zero-body
default. Do not raise the global body allowance to work around rejected requests.

## Pilot plan or operational stop denies work

A valid pilot plan intentionally returns exit 3 from `require-ready` until named
implementation and target evidence gates are resolved. Do not treat it as deployment
authority. Runtime admission/dispatch/publication settings are startup-only; reviewed
recomposition is required to resume. Never delete a claim or release an uncertain
reservation to recover. See [pilot guidance](../deploy/pilot/README.md).

## Optional report is unavailable, incomplete or suppressed

Absent reporting configuration leaves report routes unavailable while ordinary work
continues. Confirm current membership, resource rights and explicit report capability;
administrator title alone does not permit named review. Use a Monday UTC week without
custom filters. A missing token component or verified regime prevents a comparable
ratio. A correct owner pause is not an intake defect.

Small contributor groups and changed frozen releases are deliberately suppressed,
including export. Do not reset a release to obtain a second precise view. Authorized
self records and corrections remain separate. Retention applies to the original task
admission and whole reporting correction stream; a recent retry cannot resurrect an
expired intake. [Reporting policy](../deploy/reporting/README.md).

### Engineering rehearsal

A 404 on submission can mean the durable workspace service has no active matching source binding or the authenticated requester no longer owns the issue. Inspect the configured workspace, connection, container, source freshness and current assignee. A persisted connector absent from the startup work-source profile can be disabled. A waiting question holds no dispatch authority; use its current revision and authorized respondent before continuing. For an interrupted author/reviewer dispatch, inspect the persisted intent, settlement and private output reference. Do not replay a provider invocation solely because the HTTP response was lost.

If a disposable HTTPS API works with a test client but the CLI cannot select a workspace, verify the certificate subject alternative name and trust chain for the exact origin. The [CLI guide](../tools/ConfluxorCli/README.md) documents process-scoped loopback CA trust. Never disable certificate verification.

## V02.8 native verification

If Chromium is discovered but fails Mach service registration, preserve the child exit as a browser-suite failure. If PostgreSQL 17 initdb reports shmget permission denied, the disposable database suite did not start. Use an authorized native verification environment with these capabilities. The pinned bootstrap repairs missing packages; it cannot grant OS IPC permissions. [Browser setup](verification/browser-dependencies.md) · [Current verification ledger](verification/v02-8-runtime-acceptance.md)

### V03 engineering stages

Inspect `run graph TASK RUN` to identify the held resource, stage prerequisite, selected model, context digest or unsettled dispatch. Check the complete serialized prompt against the signed input allowance and output reserve. Refresh stale qualification and grants through deployment control. A client timeout, failed credentials or a closed socket alone cannot settle an external effect. Scope any replacement to the current task and inspect the previous dispatch and ledger first.

A native PostgreSQL shared-memory denial or Chromium Mach-port denial during local regression leaves the installed/browser gate open. The [V03 receipt](verification/v03-runtime-acceptance.md) identifies the tested revision, units and native verification command.

For a T05 fixed-vector failure, retain the historical binding method and compare exact serialized bytes. New version-specific fields in durable JSON need explicit omission behavior for legacy inputs. Validate both old vectors and populated V03 checkpoints using the strict PostgreSQL serializer. [Compatibility evidence](verification/v03-runtime-acceptance.md)

For a funded Build graph, inspect the role’s job and dispatch identifiers alongside `plannedFunding` and `funding`. An unused revision retains its grant but has no reservation or settlement. A completed metered child must have attributable workspace and member evidence. The installed fixture now checks the SQL ledger independently of the graph. [Corrective receipt](verification/v03-runtime-acceptance.md#workspace-funding-graph-correction)

## V04 telemetry and performance

On the managed macOS sandbox, PostgreSQL 17 may fail during shared-memory bootstrap and Chromium may fail before page creation with Mach registration denied. Keep these tests mandatory. Run the exact candidate and pinned dependency command in the [runtime receipt](verification/v04-runtime-acceptance.md). For stalled export, check the durable cursor, scoped destination, pending quarantine receipt and retention loss. [Operator procedures](../deploy/observability/README.md)

## Disposable PostgreSQL verification

Run the [native V04 command](verification/v04-runtime-acceptance.md#native-verification) with a PostgreSQL 17 tool directory on PATH. The runner records utility versions and shared preparation in the private regression directory. On macOS it reads `sysctl -n kern.sysv.shmmni` and `ipcs -m` before allocating a cluster. At least two free identifiers allow one disposable cluster and one identifier of headroom. A denied inspection, including an `ipcs` error followed by an empty table header, leaves capacity unknown. On Linux the Darwin count is unavailable by design and bounded disposable initialization checks the common prerequisite.

When `initdb` reports `No space left on device`, inspect the failing system call. For `shmget`, compare the current allocation to SHMMNI. Preserve the preflight output and pause database verification until the host administrator has reconciled capacity. Identify live servers, individual segment attachment history and independent ownership evidence before considering any separately authorized remediation. A matching Unix owner or zero attachments alone cannot establish that a segment is disposable. Keep service and unidentified segments intact. If inspection or initialization is denied in a sandbox, run the pinned candidate in the authorized native terminal. The verification tools use private temporary directories and child processes and have no host IPC-removal or kernel-tuning step.

An unexplained increase in the system-wide allocation after initialization or fixture teardown also stops further database verification. Compare before/after counts and inspect other activity on the host. A failed shared preflight leaves each dependent suite mandatory and unavailable. Independent suites can still supply evidence. The runner exits nonzero and records the reason and local diagnostic path. A product assertion or benchmark threshold failure appears against its own suite. [Original native failure and recovery](verification/v04-runtime-acceptance.md#independent-native-run-on-5-december-2026)

### Native candidate gates on macOS

A PostgreSQL preflight that reports denied System V IPC inspection stops before cluster creation. Chromium may also abort before browser readiness when Mach rendezvous is denied. The V05 stock HTTPS fixture can stop in Apple's temporary Keychain creation while loading the fixture PEM key pair. Read the stored suite and startup classification to distinguish a startup failure from an assertion. Use the registered exact-revision native runner on the authorized reference host. Preserve the failed receipt, use the already pinned browser and PostgreSQL 17 installation, and leave database, TLS and operating-system security intact. [Scalability](verification/v04-1-scalability.md) · [HTTPS fixture](verification/v05-identity-policy.md)

For a stopped V04.1 or V05 native run, preserve its diagnostics and checkout-local verifier state. Run the same pinned launcher to resume eligible suites. A failed ordered throughput gate requires investigation. [Native recovery and evidence checks](verification/native-closure.md)

## Portable runtime rejects a migrated V05 database

Run the existing migrator validation for the configured database and lineage. Check the exact candidate, database, login and migration history first. A V05 candidate preceding the runtime checkout fix rejected valid 1013 and 1014 catalogs. A repaired candidate still denies partial migration witnesses, ownership changes and grant drift. Restore the documented database contract through the authorized recovery procedure. [Expected stages and troubleshooting evidence](verification/v05-runtime-checkouts.md)

### Native performance measurements

On Darwin a disposable PostgreSQL bootstrap can fail at shared memory allocation even when the default port is free. If the IPC inventory itself reports “Operation not permitted”, retain the failed preflight and use the revision-pinned native verifier from an authorized terminal. Removing shared memory or increasing kernel limits does not resolve a sandbox access restriction. Separate worker CPU, database CPU, readiness and throughput before attributing a failed pair. [Diagnostic interpretation](verification/overnight-performance.md)


## V06 clarification and guardrail diagnostics

An authenticated clarification answer can return HTTP 202 when the saved answer
covers the question but capacity remains unavailable. For generated Build,
check the local verifier slot alongside output and concurrency capacity. The
separate author and reviewer stages reserve credit using their signed funding
kind. HTTP 204 indicates the clarification resumed.

SQLSTATE `23514` at the guardrail journal insert can identify a malformed
binding in the synthetic fixture. Both migration lineages require 64 lowercase
hexadecimal characters and accept valid early-restoration timestamps. A
persistence error at the wrapper line supplies limited origin information. Use
the bounded [V06 verification observers](verification/v06-implementation-closure.md)
to capture the numeric status, invariant, SQLSTATE and commit outcome where
available.

### V06 focused execution receipts

For the proposed registrations, use the selected-case, unittest-run and
entered-body counts together. A successful unittest result can still
follow an early stop. All three counts must match the registered body
count, with zero errors, failures and skips. A recognized PostgreSQL
prerequisite marker makes later database suites unavailable. A fixture
assertion fails its suite and execution continues for other eligible
suites. The native prepaid observer has two independent fixture lifecycle
records. [Registration and verification procedure](verification/v06-local-verification-schedule.md#registration-proposal)

## macOS .NET 10 client transport

A historical ARM64 PostgreSQL run failed TLS authentication with the default backend. The same unchanged fixture passed with `DOTNET_SYSTEM_NET_SECURITY_USENETWORKFRAMEWORK=1`. Current product artifacts and portable tools select Network.framework on startup. Check the actual running .NET version, published runtime configuration, peer chain, hostname and configured floor when diagnosing a failure. The packaged client path needs no shell setting.

Network.framework on .NET 10.0.15 can cancel receive work on raw TCP EOF before HTTP sees the peer's reply. The qualified gateway retains pending TLS records within its request deadline. A complete length-framed reply can finish after TCP FIN. Close-delimited success requires a TLS closure alert. Keep any timeout or incomplete response in the existing reconciliation path. The reference-native script diagnoses pre-dispatch clarification deferrals separately. [Batch 1 remediation](verification/v06-batch1-native-regressions.md)

## V06 Build activity, Windows archive and launchd

An HTTP 503 with publication state `Retry` can follow an uncertain PostgreSQL commit. Reconcile the same approved workspace, task, run and digest. A durable claim without a matching receipt remains unresolved. Keep its original identity when investigating. On the disposable commit-authority test, a zero-row scheduling transition before the intended fault means the standalone task registration must be checked. [Publication and fixture diagnosis](verification/v06-residual-closure.md)

A completed local Build is supported by the terminal candidate settlement. When installed API and CLI activity agree but the chart reports a wrong count, collect the bounded Batch 2 observation before assuming a client issue. It distinguishes attribution and UTC period membership, scheduler verification, coordinator outcome and publication. [Reference Mac procedure](verification/v06-product-batch2.md#reference-mac)

On Windows, a refused Git or CMS operation can indicate a noncanonical drive path, NTFS redirection, an unsafe ACL, a multiply linked file or an unavailable trusted tool. Use an approved private fixed NTFS installation and inspect its canonical paths and ACLs under the exact service identity. A duplicate output requires reconciling the original destination. Media or cleanup failure after a crash requires preserving that evidence. [Windows qualification](deployment/windows-native-qualification.md#batch-2-engineering-and-cms-checks) · [Archive recovery](deployment/recovery.md#windows-native-archive-adapter)

If the unattended launchd fixture gives no startup evidence, use the temporary domain probe before repeating the Worker test. A readable domain can still refuse bootstrap. Exit 5 on the probe precedes all product credentials and TLS. Batch 3 confirmed removal of both disposable Worker services in GUI and explicit user/Background scopes. A transient registration observation after bootout is followed by the bounded absence check. System pre-login evidence remains separate. [macOS findings](verification/v06-product-batch2.md#macos-supervision)

## V06 focused recovery diagnostics

A publication fixture setup error at `tests/independent/persistence/test_t05_postgresql.py:136` is a generic child-exit projection. When the bounded receipt shows two successful database-preparation `psql` steps followed by the first failed `dotnet`, isolate the inherited Seed build first. CS8802 and missing companion namespaces indicate the nested companion was captured by Seed's default Compile glob. Verify the exact owner-approved fixture post-image, build Seed, then publish the companion independently before running the two PostgreSQL acknowledgement bodies. [Root cause and protected procedure](verification/v06-focused-recovery.md)

Executor startup may refuse readiness when its local receipt directory, approved engine, immutable ID or ownership labels cannot be reconciled. Keep the original engine and private state together. Review the fixed failure category in the local receipt. An empty listing alone cannot prove a create request with a lost acknowledgement had no effect. [Recovery procedure](deployment/recovery.md#restore-executable-ownership-before-reopening-dispatch)

## V06 publication rehearsal and recovery receipts

When an installed publication fixture exits before readiness, inspect the
structured launch sequence and the stage of the failed restart. A disposable
portable checkout refuses application triggers and functions added by a
fixture. Use the authorised exact commit proxy fixture with the normal
portable checkout and both publication assertions. The retained focused
result reached readiness with the qualified catalog before both failing
proxy restarts. [V06 evidence](verification/v06-execution-recovery-completion.md)

A refused Git scratch or changed source approval can prevent publication. A run-detail 409 with an empty body indicates its view changed before delivery. Within a bounded polling window, use a fresh observation and require a completed run before arming the acknowledgement proxy. Keep the claim and receipt predicates tied to the same digest. [Publication evidence](verification/v06-native-closure-progress.md#stock-publication-remediation)

A refused Git scratch or Docker receipt requires exact custody and inactivity
evidence. Keep the receipt and check the approved root, effective service
ownership, native lifetime and exact scope before removing any residue.
[Recovery procedure](deployment/recovery.md)

If a .NET restore reports NU1900 for an unwritable advisory cache, use a new
owner-only directory for `NUGET_HTTP_CACHE_PATH` and rerun restore with
`--force-evaluate`. Confirm retrieval of the advisory index and its
advisory data files independently of build and test results.

## V06 legacy migration and qualification diagnostics

A fresh legacy apply or retry at migration 19 may report execution failure
while the portable lineage succeeds. The older runner omitted
`orchestrix.runtime_role` from the legacy transaction. Use the candidate
runner, preserve the existing SQL history and replay the affected workload.
An abnormal .NET exit alone does not establish its cause.

The V06 diagnostic procedure records the exact .NET exception category,
affected child, HTTP timeout phase and known terminal job state where the
retained logs are insufficient. Use only disposable native PostgreSQL
fixtures. The managed sandbox cannot provide the necessary System V IPC.
[Per-workload evidence and procedure](verification/v06-final-candidate.md)

### V06 restart and native qualification

A reflection-disabled test host failing at Git scratch ticket creation
requires the V06 source-generated receipt fix. Use the supported Git and
Python executables and retain the existing private scratch contents for
reconciliation if custody is uncertain. After fixing the source, verify both
replay and cleanup through the original restart-and-restore body.

Use a private canonical Darwin temporary directory under `/private/tmp`
when running the native and managed V06 fixtures. The platform queue
rejects symlinked state ancestry. A client timeout or server-side 499 in
publication does not identify the outcome of the database transaction.
Use the fixture's exact selected statement, commit, ready-message and
withholding receipts along with separate durable-state and external-effect
checks. [Retained diagnostic interpretation](verification/v06-native-closure-progress.md)


### Enrolled model catalogue and workspace naming

If the catalogue action is absent, inspect the current installation grants and provider list using the same identity. The Worker requires both provider scopes, an enrolled metadata adapter and a current deployment without a stop for that provider. A concurrent discovery returns 409. A malformed or unavailable adapter response leaves the original request in the governance journal. A workspace-name conflict requires a fresh read of both the committed workspace settings and naming policy revision. [Provider discovery](frontend/v06.1/provider-model-discovery.md) · [Managed naming](deployment/managed-workspace-names.md)


### Managed listener observation refused

A fenced Worker can still be draining connections when the operator tries to
bind the same port. Wait for the enrolled process to exit. Verify that the
approved endpoint is free, then repeat the exact observation approval. If the
former client trust still accepts the selected leaf, the managed root-changing
procedure keeps the epoch fenced. Check the independent trust bundles and
retained listener materials. On a managed macOS sandbox, a temporary Keychain
failure prevents the stock Worker from attaching its PEM private key. Use the
authorized target host for the installed HTTPS test.
[Managed listener recovery](deployment/management-tls-cutover.md#interruption)

### Managed OIDC observation refused

Check that the exact live revocation file matches the retained selected floor
and that the floor includes every already-confirmed withdrawal. Reissue
expired witnesses through approved custody and use a fresh witness approval
for the pending observation. Reusing signing material under another key
identifier cannot demonstrate withdrawal. When marker publication was
interrupted, resume the already committed activation before reversing it.
[Managed OIDC recovery](deployment/management-oidc-cutover.md#interruption-and-rollback)

### Same-profile OIDC withdrawal pending

Check that the witness principal matches the fenced identity and that the
selected floor preserves earlier entries. Replace expired private witnesses
under fresh exact approval for the same fence. Reapply the approved selected
floor if the live file was restored to an earlier version, then replay the
exact terminal approval. An earlier live file leaves the Worker unable to
start under the committed epoch. [Withdrawal recovery](deployment/management-oidc-cutover.md#withdraw-a-principal-without-changing-the-profile)

### Provider retirement left the epoch fenced

Check that both approved inventories and custody envelopes are still present
under their original paths. Replay the exact fence approval to complete local
retirement. Verify denial of the old credential and access with the selected
replacement against the upstream authority before producing the separate
activation approval. If the terminal checkpoint was written before marker
publication was interrupted, replay the exact activation.
[Provider retirement procedure](deployment/v06-approved-mechanisms.md#retire-one-posix-provider-version)

### Strict GitHub or Jira source request refused

Confirm the trusted bridge has the version-1 source exports and the configured
artifact pin. A gateway-only bridge refuses this profile. Check the exact
registered HTTPS origin and selected group, then current workspace authority
and credential epoch. The coordinator can refuse the write while rotation
owns its lock. If a write may already have reached the service, its recorded
outcome remains unconfirmed and the connection is closed.
[Work-source transport](verification/v06-work-source-invocation.md)

## Private artifact installation

Extract the whole matching CLI or runtime bundle. A missing sidecar runtime,
wrong CPU architecture or wrong inherited PATH can prevent startup. Invoke the
actual executable by absolute path and compare its version and SHA-256 to the
private candidate inventory. Leave TLS validation enabled when diagnosing sign-in
and use the same public trust anchor and port as the configured service for its
readiness test. If an upgrade fails, keep admission disabled and use the retained
compatible binary and recovery steps. [Private installation and recovery](deployment/distribution.md)

For the individual Mac helper, diagnose a missing PostgreSQL 17 prerequisite
before creating the private profile. Preserve an incomplete preparation and
inspect its private diagnostics. A failed native TLS import due to Apple
temporary Keychain restrictions needs a real owner-native session. The CLI
loopback anchor cannot supply issuer trust or owner reauthentication.
[Mac rehearsal and stop conditions](verification/v07-owner-native.md)

## Local engineering capture and delivery

A guarded Git apply can return conflict after the checkout's HEAD,
index or selected working files move, even if the candidate still
matches its sealed snapshot. Preserve the intervening edits. To
continue from the current checkout, create a new intent, seal its source
and independently review the resulting candidate. A lost
acknowledgement for an already committed apply can be replayed with
the same operation and exact candidate digest.

For a multi-file apply, HTTP 409 reports a conflict detected before the
operation started writing source paths. HTTP 503 with status
`reconciliation-required` means delivery may be partial or its custody
needs review. Reconfirm the same operation and candidate digest to
resume from an exact prefix. Preserve the checkout, hidden delivery
stages and protected source-artifact receipts when a subsequent edit
or missing receipt prevents safe replay.

A qualified imported Build needs an explicit provider
`LocalComputeSlots` account as well as its global and provider token
accounts. Review the pinned provisioning plan if admission reports a
capacity error or a reserved compute estimate is missing.

If the managed macOS session fails before stock Worker readiness,
check the recorded startup stage. The V08 native receipt verified
that the same runtime could attach its disposable TLS key in the
regular graphical session. Docker containment must be checked
separately. [Native receipt disposition and Git behavior](implementation/milestone-v08.md#owner-native-at01-checkpoint)

## Engineering project routes

If an explicitly enabled project mode refuses startup, check the configured
workspace identity and the runtime database's exact migration and privileges.
A deployment at legacy 35 or portable 1035 can still run its prior endpoints
with project mode unset. For project mode, use the paired 36/1036 migration
for the configured lineage and the existing verified migration procedure.
[Project policy and commands](implementation/milestone-v08.md#project-administration-and-profile-configuration)

If the CLI loses the response to a project creation request, repeat the command
with the same operation UUID, name and visibility. The existing project receipt
is returned only under current workspace authority.


## V08 protected Build and source custody

The pinned executor image must be present on the selected Docker engine.
For project-bound parallel Build the Worker checks executor readiness
before author admission. The reference .NET 10.0.100 fixture keeps its
SDK first-use state in the private candidate workspace because the
container root is read-only.

If fresh source capture is refused under an explicitly set
`CONFLUXOR_MANAGEMENT_SOURCE_CUSTODY_MIN_FREE_BYTES` reserve, verify the
available bytes on the configured custody filesystem. A sealed source can
still be inspected or reconciled under the existing authority checks.

The combined native V08 checks use a regular macOS terminal session for
disposable PostgreSQL IPC and TLS key loading. The managed environment
can validate dependency versions, cached images and browser inventory.
A native fixture must still run before recording joined acceptance.

The interrupted V08 native batch preserves individual AT04 and AT07 case
passes. AT07's later foreign receipt-read predicate passed at `27aff207`.
AT08–AT10 later passed at `4c2c9645`, and AT11 passed at `9ab7b8b7`.
AT05 passed its complete installed case at `b047322c`. All eleven V08
journeys now retain acceptance at their individually tested revisions.
AT08/AT10 originally failed with SQLSTATE
`42703` because a clarification timestamp was read from a nonexistent column.
The corrected query reads the timestamp from the recorded payload. For AT09
and AT11 outsider CLI calls, exit 5 with `workspace-denied` and HTTP status 0
means workspace selection stopped the call before a request; direct server
calls must still return 404. AT05 and AT08 continuation diagnostics report
bounded sync booleans and held reservation roles, respectively. AT10 reports
the CLI exit and HTTP envelope if execution is refused. The pinned no-network
container may expose inactive kernel interface names; use the active egress
probe rather than interface names to assess containment. Do not treat a
PostgreSQL IPC sandbox prerequisite refusal as an entered journey.
AT11's restore-ledger snapshot must read `accounting.settlement_events.observations`;
that table has no `payload` column. For AT05, inspect the fixed-class source
failure marker in the sanitized fixture worker log alongside the bounded sync
response; it contains no upstream body, target or credential.
The latest AT05 native case passed initial sync and reached signed event
admission. For a failed event status, inspect the bounded fixture stage,
expected/actual HTTP status, fixed upstream request counts and source-failure
class; the prior line-1163 receipt omitted the actual HTTP status.
The subsequent `2d9c129b` AT05 retry failed earlier, after one repository
read and before issue-list retrieval, with `unavailable=true` and the bounded
`transport` class. The WorkSource compatible adapter now keeps nonblocking
socket mode within each guarded physical send. A later failure's bounded
transport subcategory distinguishes connection, TLS, response, reset and
would-block classes without copying endpoint or credential data. Preserve
the prior receipt; the next exact candidate failed AT05 again.
At `22481b88`, the same request position failed with `io`, showing the
socket-mode change did not settle AT05. The pinned TLS fixture reproduced
`io-body-read` and `io-http-response-ended` when it replied immediately
under macOS Network.framework; the earlier delayed-response probe missed
this. The guarded source stream now retains pending TLS records at raw TCP
EOF under the existing request deadline. The fast-response sequence and a
truncated-response denial pass offline. Preserve all three native failure
receipts. The subsequent AT05-only native case passed at `b047322c`,
confirming the complete deterministic request sequence and acceptance
predicates under the corrected exact candidate.


## A qualified reference provider refuses a dispatch

Check the signed assessment's model revision, framing or tariff source,
expiry, exact provider route, and the independently qualified sender. The
subscription preview checks both configured local input limits on the exact
serialized request, including all assembled context. Metered routes retain
their separately qualified upstream token and financial limits. A consumed, incomplete or
unacknowledged dispatch permits only reconciliation of its original effect.
Keep the permit directory and the original accounting hold. Do not resend,
acquire a replacement mandate, or restore from an older permit snapshot to
recover a result. [Provider authority and scope](adr/0050-provider-control-boundary-for-bounded-live-inference.md)

## Dedicated subscription credential activation stays pending

Keep the sender paused and preserve the existing permit ledger. If the
subscription grant was persisted and only local activation was interrupted,
repeat activation with the original expected configuration digest. Use a
fresh verified grant from the same enrolled account if the original expired.
An OAuth refresh pending record requires separate reconciliation before
activation can resume. [Activation and recovery](deployment/dedicated-provider-sender.md#subscription-credential-activation)

## V11 preparation inventory

`governance/development.py readiness` returning 0 means inventory collection succeeded. Its permanent unverified blockers keep freeze and release unavailable. Missing or failed canonical selectors are errors, never empty successful inventories. Preserve the private receipt and repair the reported input. See [preparation scope](implementation/milestone-v11-preparation.md).

## Personal Qwen request fit

A refused Qwen request may exceed the wire-byte limit after JSON escaping
even when the ticket or prompt alone fits. Check the complete serialized
author or revision request and signed framing against the exact
qualification. Review uses the subscription model's independently
qualified limits. The original instruction and path excerpt bounds still
apply. A cost or deadline refusal requires qualified tariff and exposure
evidence covering the exact reservation and original dispatch. The
personal route currently uses the committed sender's 30-second cutoff.
[Request envelope](deployment/metered-local-token-accounting.md#personal-qwen-request-envelope)

## Funded imported Build admission and reconciliation

A metered imported Build needs room for four qualified invocations under
each applicable USD ceiling, including member allowance and the workspace
account. The verification lease uses local compute capacity.
The member allowance shows the admitted parent commitment before any child
leases. A child hold or confirmed debit replaces that portion of the
commitment. An allowance revocation can use only the uncommitted balance. When a metered
stage shows unknown consumption, reconcile its original dispatch and
retained output before continuing the parent. A subscription stage needs
fresh signed entitlement for the duration of its request.
[Managed engineering guide](deployment/personal-managed-engineering.md#reconcile-a-stage-before-continuing)

### Imported Build task execution conflict

Inspect the task’s run graph for its head and any outstanding work. A new
operation for that task must explicitly name the head and use a different
profile ID. Reconcile unresolved dispatches with their original identities
and holds. A capacity adjustment cannot change execution ownership.
# Qualification deferred before dispatch with mixed Build history

If an isolated pilot qualification reports `CapacityExhausted` before a lease
or provider dispatch, inspect the version 2 quarantine manifest and the
historical stage identities. A pinned uncertain reviewer requires a completed,
terminally settled author from the same run, unchanged review holds, and the
original dispatch binding. Keep unresolved usage reserved. Correct the
installed runtime or policy and recheck the durable operation before starting
a new qualification.
If a disabled-sender mixed-history rebind refuses after a qualification
deferred before dispatch, verify the job is expired, unclaimed, undispatched,
unreserved and unsettled. The retained job remains in the database; only this
exact inert state is excluded from the history binding check. A qualification
with any provider effect still requires reconciliation.

## A continued Build review becomes ReconciliationRequired

**Symptom.** `confluxor run continue TASK RUN` returns a client-generated 503
(or times out) while a personal subscription review is in progress. The review
stage then reports `ReconciliationRequired`, `terminalConfirmed: false`, and
its output-token holds keep unknown actual usage.

**Cause.** Before the correction, the `/continue` route linked the provider
effect to the HTTP request. The CLI applied its ordinary ten-second
private-loopback header deadline, disconnected, and cancelled a committed
dispatch that a real reviewer needed minutes to finish.

**Resolution.** Current runtimes stop a committed continuation only on Host
drain, and the CLI waits with its bounded extended deadline. A disconnecting
client no longer changes the effect. Do not resubmit a stranded review: its
reservation and unknown usage are preserved for reconciliation. For unattended
operation, prefer the Host engineering pump, which dispatches an eligible
renewed stage without a client request. Observe progress with `run graph` and
`candidate show`.

## A subscription review was refused locally and never sent

**Symptom.** A personal subscription review stays `ReconciliationRequired`
with unknown usage. The permit ledger has no claim for its dispatch.
Provider logs show a 403 that never reached the provider. Renewal of the
admitted review returns 409, and a retry would exceed the stage attempt limit.

**Cause.** The native sender refused the permit before sending it. Before
the correction, the Worker stamped the installed stable route on a dispatch
whose run had been admitted on the exact route, and the sender's binding
check refused it. The local refusal was then reported like an upstream
rejection.

**Resolution.** Current runtimes stamp a stable route only when the admitted
run carries one. The Worker logs a local refusal as `Subscription send refused
locally before transmission`. The sender logs `Personal subscription send
refused before transmission` with a stage (`permit`, `launch` or `database`)
and a reason code such as `dispatch-binding`. The PostgreSQL authority
function also logs `reason=<code>`. Upstream rejections are still logged as
provider responses. To recover a stranded
review:

1. Reconcile its receipt with `recovery resolve JOB DISPATCH VERSION` from a
   workspace administrator session.
   The sender fences the unclaimed permit and attests it as not sent. The stage
   settles at zero usage and releases its holds.
2. Renew the admitted review with an operator execution renewal. A refused
   renewal returns 409. The Worker logs `Admitted review renewal refused:
   run=<run> reason=<code>`. `checkpoint` means a review stage is still
   uncertain, the run is blocked for a reason other than an execution or run
   deadline, or another renewal won. `execution-renewal` means the inventory
   renewal does not match the admitted grant, route or continuity.
   `review-window:<reason>` means the review launch window is closed.
3. Submit one approved recovery with `attempt=2` under the renewed checkpoint.
   A refused recovery is logged as `Build stage recovery refused: run=<run>
   status=<status> reason=<reason> build=<reason>`. Recovery requires the
   approving operator to be an active workspace administrator.

After the recovered review settles, the engineering pump may begin Docker
verification by itself. A later `run continue` can then answer 422
`unavailable` while verification holds the run. Check `run graph` for the
`Verifying` lifecycle state instead of retrying.

The attested non-send does not count against the attempt limit. A dispatch
the sender may have claimed stays uncertain, and the lookup returns nothing
to settle. The journal reads a dispatch without a stable route only under its
dispatch-time qualification, so reconcile such a dispatch before rotating the
credential epoch.

## A stopped personal pilot cannot start after its credential expired

**Symptom.** A Host start with admission and dispatch closed stops at the
subscription sender check (Worker exit 1) after the personal access token has
expired. A never-sent review therefore cannot be reconciled before the
credential is rotated. Rotation needs a sender rebind, and the rebind guard
refuses while the successor's review attempt is still uncertain.

**Cause.** Before the correction, every sender check, outcome read and ingress
start required a current grant, including those that only read the local
journal. Rotation and reconciliation each required the other to come first.

**Resolution.** Current runtimes start a fully closed Host with
`provider-check-recovery-personal-subscription`. That check accepts an
expired grant only for authenticated local recovery of a route with a personal
Build budget. The route registers disabled, so the scheduler never proposes
it and no permit can be issued, but `recovery resolve` can read and fence the
journal. Reconcile the never-sent attempt first, then rotate the credential
and rebind the sender. The rebind guard accepts the adopted successor only when
each stage attempt is settled solely as `build-not-sent` for its own dispatch
and holds nothing. Opening admission or dispatch selects the ordinary check,
which still refuses an expired grant.

## The Host refuses to start after the sender's listener certificate was replaced

**Cause.** The enrollment pins the original receiver settings, including the
certificate digest. The Worker accepts a new certificate only as a renewal.

**Resolution.** Keep the enrolled certificate as `listener.enrolled.pem` and issue
the new one with the same key and name and a later end. Older runtimes accept only
an ingress change. Runtime 1.0.0-private.1060.7 accepts the renewed settings but still
refuses the enrolled handoff credential, and stops at startup stage `engineering`
with `configuration`. Install a later runtime; the enrollment needs no change. See [listener certificate renewal](deployment/dedicated-provider-sender.md).

## A closed recovery start refuses at personal-execution-provisioning

**Symptom.** With admission and dispatch closed and the provider grant
expired, the Host start ends with `Confluxor did not pass HTTPS readiness`.
The management log shows `startup or shutdown failed [configuration]` at stage
`[personal-execution-provisioning]`.

**Cause.** The installation's provisioning grants an output-token baseline
below the route's requirement, which only the pinned v2 personal output
policy (`personal-output.json`) satisfies. Before C7c, startup accepted that
policy only while the model qualification was current. An expired grant or
catalogue observation therefore refused provisioning, even for a closed
recovery start.

**Resolution.** Use a C7c or later runtime. A closed local-recovery process
keeps the pinned output policy while its credential epoch is current; the
route stays disabled and refuses inference. Docker must also be running,
because every Host start reconciles Build verification before readiness.

## A Build run blocked with ArtifactIntegrityError after a client timeout

**Symptom.** A successor Build run that adopted a completed author becomes
`Blocked` with `ArtifactIntegrityError` (reason 14) shortly after a `run
continue` whose client gave up or disconnected. Renewal then returns 409
`checkpoint`, and recovery cannot proceed.

**Cause.** A continuation keeps running after its client leaves, and it
re-checks the caller's identity, which also binds the request's TLS
connection. Before the correction, the adopted-author and accepted-output
paths treated a lapsed identity as an unreadable artifact and recorded a
permanent integrity fault.

**Resolution.** Current runtimes return the continuation as unavailable
without recording a fault. Only evidence or output that fails verification is
an integrity fault. Older runtimes could block the run permanently. Inspect
the run's `engineering_runs` state and its governance events before deploying
a corrected runtime.

