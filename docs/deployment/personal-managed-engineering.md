# Managed engineering on a personal Mac

> **Current scope:** This is the personal installation runbook, not a deployment of the shared AWS Team form factor. The integrated [Build lifecycle](../architecture/build-lifecycle-current.md) adds optional sealed checks and review policy, bounded revisions and typed recovery. Use current qualification receipts, not example limits or identities, to select a route. Evidence of one live draft journey is recorded in [current status](../current-status.md).

The opt-in personal engineering profile uses the existing managed GitHub
source, backlog, draft and provider paths over the private native listener. It
uses the existing macOS account principal. A claimed workspace and a project
can remain on this installation while configuration is prepared. They do not
grant a recipient permission to infer, read a repository or publish.

The Worker can record short-lived catalogue evidence for an activated local
subscription sender. The observer binds the authenticated catalogue result to
the named installation, exact registered model, sender configuration, listener,
permit authority and credential epoch. A grant rotation or configuration change
requires a fresh observation. The evidence records local provenance. Managed
gateway registration still uses the signed assessment, and the observer itself
does not enroll a sender or admit work. Both roles still require separate
dispatches, and reviewed changes still require engine verification.

The native subscription receiver can explicitly select
`personal-installed-subscription-catalogue-v1` in its pinned personal
configuration. This mode rechecks the protected grant and listener binding at
startup and before provider contact. Renewing the catalogue observation within
the same grant and configuration retains the qualification identifier. A
changed credential epoch, withdrawal or expired observation closes the route.
The compatibility catalog uses the reported qualification epoch in
`gateways.personalCatalogueEpoch`. A policy-bound personal Build can use the
reported stable route in `gateways.personalBuildRoute` and the same value in
its Build policy's `qualifiedEvidence`. Configure one catalog selector.
Select the exact receiver settings pin through `personalSenders.subscription`
in the Host selection. The Worker verifies the enrolled installation and
selected receiver separately from the Build policy. Use a direct imported
Build catalog with no signed gateway files, alternate routing preferences or
pre-issued run grants.

The authenticated qualification readback labels this evidence as
`personal-installed-subscription-catalogue-v1`. A fresh observation must
cover each dispatch deadline. After approved credential activation and any
required disabled-sender rebind, a restarted Worker with the same stable route
pin verifies the newly selected epoch. Each dispatch and receipt keeps its
exact epoch. The prior Worker loses its dispatch authority and completed stage
outputs stay available for the next stage.
Supply the personal receiver's self-signed `localhost` certificate as its
protected `listener.pem` and pin the DER SHA-256 in the receiver settings.
The Worker trusts that exact certificate for this loopback route only.
TLS 1.3, hostname validation and certificate pinning still apply.

The observer and native sender run under the same macOS account as the
personal Worker. Private files and scoped application checks protect the
normal execution path. Another process with that account's privileges can
access or modify those files, so this setup provides no OS-level isolation
against that process.

## Claim the workspace and create the project

For native publication of an imported Build, select the stock HTTPS publisher
with `remoteBuildsOnly` and pin the publication configuration in the managed
engineering selection. Keep publication closed during staging. The catalog's
repository, target branch and reviewers must match the intended project and
publication scope. The Build policy supplies the checks used for imported
drafts. The Issues, Git Contents, publication API and Git branch credentials
have separate custody. Only the stock publisher uses the publication
credentials.

On successful Build completion, the Worker materializes the reviewed change
in private Git storage and binds the commit and tree to the exact manifest.
An authorized reviewer gives explicit approval through the installed candidate
approval flow. The publisher checks the manifest and current repository
authority before recording a claim and creating the draft. If acknowledgement
is lost, use the installed candidate reconciliation command for the same
digest. A policy-bound Build reports `ArtifactIntegrityError` if the verified
diff or commit marker is missing or damaged. Preserve the candidate custody
and compare it with the verified backup before trying to continue.

For a new named production profile, use the installed tools. Use its existing
name throughout if already prepared. The commands below leave inference
closed. An existing workspace or project can be reused.

```sh
profile=confluxor-production
worker=/Applications/Confluxor/Confluxor.Worker
host=/Applications/Confluxor/host/ConfluxorHost
cli=/usr/local/lib/confluxor/cli/confluxor
engineering="$HOME/.confluxor-local-profiles/$profile/profile/engineering"

uid_for_operation() { /usr/bin/uuidgen | tr '[:upper:]' '[:lower:]'; }
digest() { /usr/bin/shasum -a 256 "$1" | /usr/bin/awk '{print $1}'; }

"$host" local --profile "$profile" status
"$cli" local --profile "$profile" --owner bootstrap --json bootstrap status
"$cli" local --profile "$profile" --json workspace list
"$cli" local --profile "$profile" --json project list
```

When the workspace is unclaimed, use the owner UUID reported by bootstrap
status and claim it with the same bootstrap purpose. Create the personal
project only if it does not already exist. Use the workspace and project IDs
returned by the CLI in your configuration, and use the owner UUID as the
installation UUID and principal.

```sh
"$cli" local --profile "$profile" --owner bootstrap bootstrap personal-workspace \
  "$(uid_for_operation)" "$owner" Confluxor
"$cli" local --profile "$profile" project create personal Confluxor/confluxor "$(uid_for_operation)"
```

For a profile which has never been prepared, run `"$host" local --profile
"$profile" prepare` and `"$host" local --profile "$profile" start
--engineering-setup` before claiming the workspace. Select the production
database through the normal prepare mode. An existing rehearsal profile
cannot adopt the managed configuration.

## Prepare the existing managed policies

An existing named personal installation can prepare its disabled subscription
sender database role during offline maintenance. Stop the named installation
with the Host and retain an exact private cold copy of its PostgreSQL data
directory on persistent storage. Pass the copy and the current closed
selection digest to the Host.

```sh
"$host" local --profile "$profile" enroll-subscription-sender "$cold_database_copy" \
  "$workspace" "$provider" "$qualification_digest" "$authority_epoch" --closed-sha256 "$selection_digest"
```

The command checks that the database is stopped, compares the copy's file
contents and verifies page checksums. It uses the existing database authority
schema under the scheduler lock. It requires the persisted personal owner and
workspace and refuses conflicting bindings. On success the login remains
disabled, the authority remains disabled and the PostgreSQL ingress rules
remain unchanged. A subsequent exact retry requires a fresh cold copy of the
current database. Preserve the original cold copy for recovery.

With a fresh, exact cold copy of the enrolled cluster, the same stopped
profile can prepare the receiver login:

```sh
"$host" local --profile "$profile" prepare-subscription-login "$enrolled_cold_database_copy" \
  "$workspace" "$provider" "$qualification_digest" "$authority_epoch" --closed-sha256 "$selection_digest"
```

The Host keeps the password in the private subscription receiver directory
and adds one loopback-only `hostssl` entry for the dedicated sender role.
The existing catch-all rejects remain in place. The authority row remains
disabled, and the closed management selection remains pinned. A matching
retry uses the same password and verifier.

Before the first dispatch, a changed catalogue qualification can rebind the
existing disabled sender with the stopped Host and a fresh verified cold copy.

```sh
"$host" local --profile "$profile" rebind-disabled-subscription-sender "$cold_database_copy" \
  "$workspace" "$provider" "$previous_qualification" "$qualification_digest" \
  "$authority_epoch" "$receiver_settings_sha256" --closed-sha256 "$selection_digest"
```

Refresh the pinned receiver's catalogue observation before rebinding. The Host
requires the same deployment, workspace, provider and authority epoch, the
exact prior qualification, a disabled authority row and no scheduler history
for that provider. The scoped login remains unchanged and dispatch stays closed.
After an interrupted command, reconcile the row against the cold copy before
taking another action.

For an authorized qualification, first select the exact personal receiver in
the closed profile and refresh its catalogue observation. Stop the profile,
retain a fresh exact cold copy, and use `enable-subscription-authority` with
the same arguments as `prepare-subscription-login` and the current closed
selection digest. The Host checks the receiver's provider, qualification and
database epoch before changing the existing authority row. This leaves the
profile stopped and its admission, dispatch and publication flags closed.

To withdraw the same authority, stop the profile, restore its closed
selection, retain a fresh exact cold copy, and use
`withdraw-subscription-authority` with the original scope. Withdrawal does
not require a current catalogue observation. Both operations refuse a
different owner, workspace, provider, qualification or epoch and use the
existing PostgreSQL scheduler lock.

An accepted Build with an unresolved author requires a separately pinned
execution renewal for the same operation. The optional `authorRecovery`
entry binds the prior job, dispatch and digest of the consumed work
permit. The scheduler preserves the prior job and holds, requires an
unchanged input, and refuses a second recovery authorization. Keep
the selection closed until the exact recovered workflow is verified on
the installed sender and scheduler.

The subscription sender verifies the previous attempt under the same
PostgreSQL lock that protects dispatch. The sender requires scoped
database evidence of the prior unresolved job and its full reservations
before it contacts the provider. The additive migration updates the
existing scoped function with its existing signature and grants.
Recovery is refused until the database can supply this evidence.

Use an owner-only `engineering` directory (mode 0700), with configuration
and credentials readable only by their intended owners. Keep configurations
and credentials out of the repository and all agent-visible source folders.

- Prepare an exact catalog, profile inventory, source and Build policy using
  the existing [engineering catalog](../../deploy/engineering/README.md) and
  [remote acquisition and draft contract](../implementation/milestone-v08.md#managed-remote-source-acquisition).
  The source, profile, work-source connection, publisher and catalog must
  agree on the actual workspace, project, approved repository, branch, source
  revision and principals. Select a contained Build executor and protected
  verification. Keep the repository acquisition, issue import and publishing
  credentials separate. The issue credential needs read access to Issues in
  the enrolled repository. The publisher uses the existing dedicated draft
  permissions for that repository.
- Configure the existing [dedicated sender](dedicated-provider-sender.md) for
  ChatGPT subscription or Bedrock. The profile uses the public gateway key and
  the qualified route. Provider secrets stay under the sender identity in the
  documented credential facility. No private gateway key or provider secret
  belongs in this installation's managed settings. The ordinary Worker does
  need its own route-bound receiver bearer. Use the [existing provider custody
  and rotation procedure](v06-approved-mechanisms.md#qualified-gateway-credential-versions)
  to stage that bearer with its exact endpoint, model and certificate binding.
  Select the provider-only epoch through `LOCAL_PROVIDER_EPOCH_FILE` and
  `LOCAL_PROVIDER_EPOCH_SHA256`. Select its approved `PROVIDER_CREDENTIAL_VERSIONS`
  inventory and distinct Worker-private `PROVIDER_CREDENTIAL_DIRECTORY`.
  These paths are relative to `engineering/`. The epoch file must be named
  `credential-epoch.json` in its coordinator directory. Native management
  TLS, PostgreSQL and account identity do not use this provider epoch.
  Missing, mismatched or withdrawn Worker custody prevents inference.
  A stopped named personal installation can enroll its first local
  subscription receiver with the installed Host. Use the exact fresh personal
  catalogue observation, closed selection and staged inventory. The inventory,
  versions and resulting epoch are kept in `engineering/subscription-handoff`.

  ```sh
  "$host" local --profile "$profile" enroll-personal-receiver "$receiver_settings_sha256" \
    "$provider_inventory_sha256" --closed-sha256 "$closed_selection_sha256"
  ```

  Pass the exact SHA-256 pins in lowercase. The Host reports the enrolled epoch
  digest in lowercase for direct use in the selection.
  Set the closed policy's `LOCAL_PROVIDER_EPOCH_FILE` to
  `subscription-handoff/credential-epoch.json` and pin the returned digest.
  The first enrollment verifies that the mounted credential matches the
  receiver and keeps a separate durable journal. It starts no process,
  grants no scheduler authority and prepares no provider request. If a
  command is interrupted, compare the journal and marker before retrying.
  Later rotation uses the independent credential coordinator approval and
  backend proof. Managed and metered profiles retain their existing gates.

  A ChatGPT grant must retain
  its usage and purchased-credit restrictions and its exact local input
  envelope. A metered route must have qualified input and output bounds,
  applicable tariff, a maximum exposure reservation, and settlement controls.
- Use the pinned personal `provisioning.json` for the member allowance and
  provider/global capacity. Its provider rows must match the enabled catalog
  routes. A dedicated metered route requires the existing version 3 plan with
  member, provider and workspace metered limits. Keep admission and dispatch
  closed while preparing the plan. For editable generation, routing and
  execution settings, enroll the existing pinned generation inventory. Its
  default catalog file is named by the default generation UUID without
  hyphens, followed by `.json`. The generation inventory uses the same
  verified personal installation context as the pinned single catalog.
  Managed deployments retain the managed provider policy.
- Prepare an [installation grant declaration](../frontend/v06.1/integrated-management.md)
  for this installation and the exact owner. Include the needed read and
  manage operations for providers, finance and execution separately. For
  workspace provider policy, include an
  `installation.workspace-providers.manage` grant bound to the production
  workspace. The grant file is the authority for these scopes. Naming an
  operation on the CLI cannot grant it.

Activate the reviewed grant file using the shipped Worker command. Use
`uninitialized` only for a new declaration. On updates, obtain the current
activation ID with `installation-grants status` and use it as the prior
receipt.

```sh
grants="$engineering/installation-grants.json"
"$worker" installation-grants activate "$grants" "$owner" uninitialized "$(digest "$grants")"
"$worker" installation-grants status "$grants" "$owner"
```

### First limits from the portal

In the native window, the personal workspace page can ask the owner for the
first limits before any engineering setup exists. It shows the form only when
the window provides a `confluxorLimits` message handler, and sends it once per
save:

```json
{ "version": 1, "workspace": "<workspace ID>", "memberUsd": "25.50", "outputTokens": 200000, "concurrentBuilds": 1 }
```

- `memberUsd` is text with up to six decimal places. The file needs the same
  amount as a JSON number, written from a decimal and not a floating-point
  value. It is the limit for `memberUsd` and the metered USD accounts.
- `outputTokens` (1 to 100000000) and `concurrentBuilds` (1 to 32) are for the
  global and provider `OutputTokens` and `ConcurrentExecutions` accounts.
  `LocalComputeSlots` accounts, where a provider needs them, are not asked for.

The page writes no file and starts nothing. The window must check the values
again, confirm them natively, and write and pin `provisioning.json`. The page
keeps an open or saved request for its workspace and signed-in session only, so
another workspace or a new session can send its own. The window therefore refuses
a second request while one is open, resolves the message only when the limits
are saved and rejects it in every other case. Once limits exist, it no longer
provides the handler. When the session ends while its confirmation is open, it
closes the confirmation and rejects the message.

The page does not know the catalog, so the window must reject limits that the
Worker would refuse: too few tokens or Builds for the catalog (parallel authors
need 2 Builds), `0` USD or less than the route's maximum with a metered
route, and more than `0` USD when every provider is local.
No window provides this handler yet.

### Closed pre-submit selection

For an installation using the pinned native HTTPS bridge, set
`subscriptionTransportSha256` in the Host selection. It pins
`senders/subscription/transport/selection.json`, which in turn pins
`bridge.dylib`, `root.der`, and `revocations.pem`. The receiver
checks these before startup and allows only the registered route's exact
TLS 1.3 destination.

The owner can isolate one unresolved personal qualification with
`qualificationQuarantineSha256` and `qualification-quarantine.json`.
The scheduler checks the original dispatch, expired lease, personal
subscription authority and reservation digest. It excludes the expired
local occupancy for matching work while retaining the original token and
concurrency reservations, permit and unresolved outcome.

In an account-backed personal installation, the owner can read workspace
provider eligibility with the installation's provider-read grant and
current workspace administrator membership. Provider policy changes and
routing administration still require the workspace-scoped management grant.

The qualification scheduler uses a separate work reference for one
fixed, source-free subscription request. Admission requires an active
workspace administrator, current operation authority and enrolled
accounting. An exact claim reserves output tokens and execution capacity,
and ordinary workflow polling skips qualification work. The qualification
runner checks the fixed prompt and pinned provider, model and qualification
before using the normal signed receiver path. The installed management
entry point is available only when an account-backed named pre-submit
profile explicitly pins `engineering/qualification.json` with
`qualificationSha256` in its selection. The file declares version 1,
the installation ID, and `scope` with the operation UUID, workspace,
owner, route (provider ID and model), qualification digest, issue and
expiry timestamps, and the receiver's output-token ceiling. Its lifetime
is at most five minutes. The qualification digest comes from the installed
personal catalogue tied to the sender's credential epoch.

During authorized qualification, use the installed
`platform qualification start OPERATION` command once. Reconcile the same
operation with `platform qualification status OPERATION`. Status reports
durable execution identity, terminal state and available token usage. A
partially completed operation never authorizes another provider request.
Keep the pin absent during bootstrap and ordinary pre-submit operation.
Live receiver acceptance remains separate from offline verification.

For a named personal deployment with exact quarantined work, the optional
`personalOutputSha256` selection pins `engineering/personal-output.json`.
The policy matches the personal owner, workspace, provider reference, and the
existing global and provider output account IDs and limits. It can raise the
local admission limit within twice the original amount while retaining all
accounting definitions, prior holds and actual usage. The scheduler applies
the policy only when original quarantine evidence is still intact. Managed
providers, USD accounts, credit settings and concurrency are unaffected.

The stopped host can restore a personal sender bound using
`restore-personal-subscription-output` with the current receiver configuration
digest, the exact `maximumResponseTokens` from the pinned output document,
and the closed selection digest. Restoration is capped at 1024 and uses the
existing activation fence, same grant, authenticated catalogue observation
and closed receiver rebind.

When sizing personal subscription capacity, allow for the qualification
request and all four possible Build inference requests, including a revision
and its review. Qualification reserves its configured maximum until settlement
records actual usage. The independent engine verifier needs a local compute
slot and concurrency capacity and has no provider output-token reservation.

A named personal profile can use `preSubmit: true` in its pinned native
selection to validate enrolled receiver custody, protected remote source
configuration, provisioning and the remote-only publisher target before task
selection. Keep admission, dispatch, guarded apply and publication disabled.
The Worker holds no active publisher for this selection and loads no Build
policy. Personal execution provisioning can still record the pinned capacity
during startup.

For a real Build, pin the task's exact writable scope and protected verifier
in the Build policy. Put `verification.dockerConfigDirectory` and
`verification.ownershipDirectory` in private directories inside the named
installation's `profile` directory. Keep the same ownership directory with
the same engine across restarts so recovery can read its receipts. The
configuration and ownership paths must be physical directories with no
shares or symlinks. A launchd Worker can stall on access to a verifier
directory under Documents even when the invoking CLI can read it. The
Worker rejects an out-of-profile selection before verifier recovery starts.
Keep the existing source, provider and native publication controls. When receiver qualification has finished and its
outcome has been reconciled, a running named personal profile with one pinned
subscription sender can load the Build selection using
`ConfluxorHost local --profile NAME switch-personal-build ABSOLUTE_SELECTION --sha256 SHA256`.
This replaces the management Worker and retains the same PostgreSQL and
subscription-sender processes. It checks the loaded process owners, images and
arguments, and rejects changes to the receiver, funding, quarantine or
publication settings. A startup failure leaves the receiver and database
available for readback. Inspect the private management log and reconcile any
outstanding operation before using the normal stop and closed start to recover.
Other topology changes use the stopped-pilot lifecycle.

The closed pre-submit configuration grants no task write
authority. Use a remote Git project policy with `preSubmit: true`, an exact
source policy digest, the registered connection and container, and
`executionPolicy: null`. Its project profile remains visible, and intent
resolution refuses it. The pre-submit catalogue can list protected remote
documentation as read context and must declare empty writable paths and no
executable checks.

Enroll the executable policy separately from its pre-submit policy. For a
task-scoped personal pilot, set `importedTask` in the executable project policy
to an object with `task` (the imported task UUID) and `revision` (the exact
authenticated task revision). Set `executionPolicy` to the digest of the
Build policy containing the authorized paths and verifier. Retain the pinned
remote source policy, including any explicit absent-path grants. The Worker
checks the task pin at intent creation, source acquisition, scheduling and
verification. Managed installations and read-only policies reject this field.
If the task changes, verify its new scope through the authorized workflow
before enrolling a new binding and profile revision. A stale intent stays
bound to its original revision.

### Native selection

Set `managedSha256` in the existing `selection.json` to the digest of
`engineering/managed.json`. Keep the existing `installation`,
`catalogSha256` and `profilePolicySha256` pins. Use
`localBuildSha256`, `gatewayTrustKeySha256` and `provisioningSha256` to
bind the reviewed inputs before enabling the corresponding effects. Start
with `admission: false`, `dispatch: false` and `guardedApply: false`.
The original native selection works without `managedSha256`.

The following illustrates the managed settings for manual issue sync and
remote-source Build. Add an actual work-source registration before using the
source. The shown relative paths resolve inside the private engineering
directory. The keys use the existing management configuration names without
the `CONFLUXOR_MANAGEMENT_` prefix.

```json
{
  "INSTALLATION_GRANTS_FILE": "installation-grants.json",
  "FUNDING_CEILINGS": "managed",
  "REMOTE_SOURCE_POLICY_DIR": "sources",
  "WORK_SOURCE_CREDENTIAL_DIRECTORY": "issue-credentials",
  "WORK_SOURCES": [],
  "PUBLICATION": "disabled"
}
```

`WORK_SOURCES` uses the existing [GitHub work-source schema](../configuration.md#work-sources-t02-draft).
Set the `credential` reference to a name such as
`CONFLUXOR_WORK_SOURCE_TOKEN_CONFLUXOR_ISSUES`. Place the repository-scoped
credential in the owner-private file
`issue-credentials/confluxor_work_source_token_confluxor_issues` (mode 0600).
Do not put the credential value in JSON or a command argument. The adapter
still pins the numeric repository, connection, tenant and enrolled readers.
For a compatible HTTPS source, a managed macOS selection can explicitly set
`"WORK_SOURCE_TLS_BACKEND": "platform"` in the pinned `managed.json` with a
nonempty `WORK_SOURCES` array. The Worker applies that selector at startup.
Omitting it preserves the default backend. Source peer and hostname checks,
credential pins and the PostgreSQL authorization fence still apply.

On the default macOS backend, the TLS callback queues a bounded copy of the
encrypted source request and returns before the PostgreSQL authority check.
The source socket sends the record only under the existing database writer
fence. Response processing waits for the queued write to complete. This lets
the source and PostgreSQL connections use Network.framework in the same
Worker process without blocking its TLS callback.

For governed draft publication, add `GITHUB_PUBLICATION_FILE` and
`GITHUB_PUBLICATION_SHA256` for the existing reviewed publisher selection,
then set `PUBLICATION` to `enabled` after its separate credentials, exact
reviewer and independent verification are configured. The setting makes the
draft operation available for subsequent exact approval. It creates no
reference or pull request at startup. This private mode does not receive
public webhook traffic.

Other supported settings are `ENGINEERING_FILE` (an alternative catalog
path, including a generation inventory's default catalog),
`ENGINEERING_GENERATIONS_FILE` with `ENGINEERING_GENERATIONS_SHA256`,
`FUNDING_ALLOCATIONS_FILE` with `FUNDING_ALLOCATIONS_SHA256`,
`MODEL_CATALOGUE_FILE` with `MODEL_CATALOGUE_SHA256`,
`MODEL_QUALIFICATIONS_FILE` with `MODEL_QUALIFICATIONS_SHA256`, and
`REPORTING_FILE`. The existing Worker validates each selection and its pin.

After draining an existing deployment through its normal controls, stop and
start only this named profile. Record the previous approved selection and
its file versions for rollback. Recompute and review the pins when changing
a configuration file.

```sh
selection="$engineering/selection.json"
"$host" local --profile "$profile" stop
"$host" local --profile "$profile" start --engineering-profile "$selection" --sha256 "$(digest "$selection")"
"$host" local --profile "$profile" status
"$cli" local --profile "$profile" platform providers
"$cli" local --profile "$profile" platform finance
"$cli" local --profile "$profile" platform execution
"$cli" local --profile "$profile" workspace providers
"$host" local --profile "$profile" portal
```

## Run one authorized issue

1. Enroll a code profile bound to the reviewed remote source and execution
   policy. Use `project save-profile PROJECT new 0 NAME POLICY OPERATION` in
   the local CLI or the existing project profile view. In the portal, open
   the engineering workspace and use **Admin mode** to sync the enrolled
   source. Give only independently verified GitHub actors the matching local
   mapping. Switch to **User mode** to select the imported issue.
   The local CLI can read the enrolled source checkpoint with
   `source status CONNECTION CONTAINER` and synchronize one page with
   `source sync CONNECTION CONTAINER`. Use `source reconcile CONNECTION
   CONTAINER` for a full scan, continuing while the receipt reports
   `more: true`. If an incremental scan was already in progress, the
   Worker finishes it at its original watermark before the next reconcile
   request starts the full inventory. The Worker checks the same workspace
   administrator and source registration authority as the portal.
2. Select the enrolled project and profile. Request Build for this issue
   revision under an eligible route, exact source and available funding.
   Capture the source and submit the intent in the portal, or use
   `run intent PROJECT PROFILE REVISION Build OPERATION task TASK TASK_REVISION`,
   `run capture-source OPERATION EXPECTED_RUN` and
   `run execute-intent OPERATION` in the local CLI. Use the run identifier
   returned by the intent. Investigate an unavailable route or unknown
   effect through the existing evidence and reconciliation paths before
   attempting another dispatch. An issue whose text is over 8,192 UTF-8 bytes
   is refused here, before a run exists. Shorten or split it, sync the source
   and request the Build again.
3. Review the generated diff, protected checks and independent outcome for
   the exact candidate. Obtain the draft manifest in the portal or with
   `candidate manifest TASK RUN`. Use the interactive approval flow to
   approve that exact digest. The CLI commands are `candidate approve TASK
   RUN` and then `candidate publish TASK RUN DIGEST` in the interactive
   `confluxor local --profile confluxor-production` session. Both commands
   first check the issue on GitHub. If it changed since the last sync, they
   stop with `issue-changed`. If GitHub does not answer, they stop with
   `issue-unavailable`. The draft links to the issue with `Refs`. Merging it does not
   close the issue. The resulting draft remains subject to independent human review and the repository's protected PR process; publication never authorizes a merge.

### Rehearse an imported Build with separate review

Use a version 2 local Build policy in the disposable offline rehearsal
deployment. Set `reviewImportedBuild` to `true` and leave
`parallelAuthorPaths` unset. Bind the policy to the fixture issue source
and pinned remote Git source. The Worker creates separate zero-dollar author
and reviewer jobs, confirms each terminal settlement, then runs the pinned
checks. The run graph identifies both dispatches and the verification step.
If the first reviewer requests a change, the workflow allows one revised
author and reviewer round under the same task and source pins. The version 3
review response binds the exact policy and diff. It can accept, request a
revision or reject. A revision or rejection names a changed path and includes
a finding. An accepted proposal still runs the deployment's pinned checks.
The one-revision rehearsal above is a specific fixture, not the current maximum. For a policy-bound Build with several sealed rounds, provision for the full admitted graph and the global/provider local-verification capacity. Use [current sealed options](../architecture/build-lifecycle-current.md#sealed-build-policy-options); do not reuse the example four-call or five-lease sizing when a different graph is approved.

### Configure a qualified local imported Build

Use a pinned version 3 Build policy with `reviewImportedBuild: true`.
Leave `parallelAuthorPaths` unset. Pin the independently reviewed route's
recipient, model, qualification digest and grant expiry. Bind the project
profile to the managed GitHub work source and the pinned remote Git source.

| Funding | Build policy `maximumUsd` | Additional requirements |
| --- | --- | --- |
| `Local` | `0` | Qualified loopback recipient inside the deployment. Each inference lease uses a provider compute slot. |
| `Subscription` | `0` | Dedicated subscription sender, current independently signed entitlement below 10% used, and zero additional usage credits. |
| `MeteredMonetary` | Four times the signed per-call USD maximum | Dedicated metered sender, independently qualified all-in tariff, and global, provider, workspace and member USD ceilings. |

Provision global and provider output-token capacity and a provider
`LocalComputeSlots` account for the final local verification lease. Policy-bound
Builds also use a global `LocalComputeSlots` account to bound contention across
routes. An expired catalogue observation leaves its matching provisioning plan
valid and inference disabled. Metered
admission commits the full amount for author, review and the optional revision
pair. Each child lease reserves its exact amount under the same accounting
lock, and its hold or actual debit offsets the run commitment. Unknown debit
retains the child hold. A funded Build needs an authoritative settlement and
retained output before a dependent stage uses that response.

For a mixed qualified Build, admission also commits the output-token bounds
for the original pair, the conditional revision pair, and local verification.
Size the global account for all five bounds and each provider account for its
own stages. The author account also covers verification. Applicable token
periods must cover the grant expiry. The scheduler charges the original
accounts as stages lease and settle, releases unused commitment at closure or
grant expiry, and retains unresolved child holds.

For the provider-managed personal route, provision global and provider token
capacity for four inference stages and one local verification lease.
Admission commits this capacity independently of subscription billing.
Each lease converts its part of the commitment into a reservation.

Pin each writable CLI or onboarding document path individually. Independent
regression additions also need an explicit absent-path grant. Export requires
current source authority, review of the exact diff and the configured local
checks. Draft delivery has separate authority. Installed management HTTPS
and live provider qualification have separate acceptance gates. On macOS,
a funded route using the standard TLS 1.3 transport requires the default
Network.framework backend. The process-wide `WORK_SOURCE_TLS_BACKEND=platform`
compatibility selection cannot meet that transport floor.

For personal imported CLI Builds, prepare a private verification image with
`sh scripts/distribution/prepare-cli-verifier.sh ABSOLUTE_NEW_PRIVATE_DIRECTORY SDK_IMAGE_AT_SHA256 PYTHON_IMAGE_AT_SHA256`.
Select cached Linux ARM64 Ubuntu Noble images for the official .NET SDK and
Playwright. Use the repository's supported .NET SDK and verify the Python
runner before staging. Run the command from the exact integration revision.
It packages the committed CLI build inputs and the SDK in the image and
records the revision and the full local image ID. Preserve the image by
exporting it to private storage if it must survive engine replacement.

Use that `sha256:…` ID in the personal imported Build's existing Docker
verification policy, with its exact engine identity and private ownership
directory. The pinned verification command can run `/opt/verify-cli` to
compile the candidate overlay with offline restore, then run the independently
specified checks against the compiled CLI in
`/workspace/.verification/tools/ConfluxorCli/bin/Release/net10.0/`.
The image supplies compilation dependencies. It grants no writable paths.
Managed Builds still require a registry digest. The stock verifier continues
to require an image without declared volumes and launches without networking
or host mounts. A compile pass establishes compilation only.

### Recover an expired execution window for a sealed intent

The installed personal Build inventory supports one optional
`executionRenewal` entry. Use it only after authoritative readback confirms
the accepted operation, its immutable source seal and the absence of a
scheduled run. Confirm the outcome of any interrupted execution request
before proceeding.

Keep the original Build policy file and task-bound profile unchanged. In
the hash-pinned Build inventory, retain the original `policies` entry and
bind the renewal with `workspace`, `principal`, `operation`, `run`,
`project`, `profile`, `profileRevision`, `task`, `taskRevision`,
`requestDigest`, `executionPolicy`, `sourceDigest` and `qualification`.
Use the original request digest, Build policy SHA-256, source seal digest
and selected sender's catalogue qualification digest. Use UTC `startsAt`
and `expiresAt` values. The window starts at or after the original expiry,
lasts at most 60 minutes (the longest personal Build lease) and ends within
the active provider grant. Each remaining stage needs the route's whole
execution bound of grant left when it is dispatched. A 900-second route
therefore needs at least 15 minutes for one stage and about 50 minutes for a
review, a revision and a final review. The former 12-minute limit predates
900-second routes.

The Worker accepts this inventory only for the installed personal,
provider-managed subscription Build with separate author and review
dispatches on the same registered route. It verifies the existing session,
profile, assignment, source authority, provider evidence and verifier
through normal execution. First admission stores the renewed grant in the
same transaction as the original run's scheduling record. A different
window produces a different grant revision and conflicts with an existing
admission. Keep the exact inventory pinned while the admitted run proceeds.

If the same registered grant has rotated its active credential, the renewal
may also include `continuity` with `previousCatalogueFile` and
`previousCredentialSha256`. Use the protected original catalogue file and
the previous activated credential digest from its verified receiver
observation. Set `qualification` to the current verified receiver epoch.
The Worker reconstructs the old qualification digest from current
installation, receiver and sender evidence, changing only the activated
credential digest. It checks the original Build's catalogue pin and compares
the two catalogues with only the qualification selection changed. Use the
product's sender activation and database rebind procedures for the current
epoch. The inventory supplies execution eligibility only for that sealed
intent and does not activate a sender.

For author recovery after a refresh of the same personal registration, the
renewal carries both the credential continuity evidence and
`authorRecovery.previousQualification`. Pin the latter to the qualification
of the original consumed dispatch. The deployment verifies the previous
catalogue and credential binding, and the current catalogue separately.
The scoped sender also checks the previous qualification against the old
parent checkpoint and unresolved dispatch. This path requires migration 1047.
A still-unknown original request remains fully reserved.

### Bound the writable source context

In a pinned local Build policy version 2 or 3 for a remote Git source,
use `writableExcerpts` to give a serial author a byte range within an
existing file. For example, an entry for `tools/ConfluxorCli/Program.cs`
has `byteOffset` and `byteLength` fields. Compute the zero-based offset
and positive length from the exact bytes at the captured Git revision. The
range must lie on UTF-8 character boundaries and fit within 8,192 bytes.
Include the path in `writablePaths` as well. Pin the policy again after
any change to the grant.

The author and reviewer receive that excerpt and its preimage digest.
The author returns the replacement excerpt in the existing `utf8` field.
The Worker reconstructs the file with all bytes outside the grant intact.
Each excerpt replacement has the same 8,192-byte ceiling. New additive
regression files still use explicit absent-path grants. Protected checks
and exact candidate export use the reconstructed full files.
A configured excerpt reduces disclosed source context, while the selected
provider still checks the complete request and generated output.

The standalone macOS `ImportedSourceJourneyChecks.cs` regression joins the
guarded HTTPS issue adapter, disposable PostgreSQL runtime, exact imported
Build intent and pinned HTTPS Git capture. It accepts the disposable database
port, database TLS anchor, SCM fixture descriptor and absolute Git executable,
in that order, with the disposable database password on standard input.
It verifies that withdrawing the source assignment fences the sealed intent.
The fixture uses the existing V08 SCM peer and starts no management listener,
inference, executable Build checks or publication.

The standalone macOS `DockerBuildImageVolumesChecks.cs` regression checks
the stock verifier's preflight with the approved Docker executable and
socket, private fixture configuration and ownership directories, engine
identity, and two cached image digests. Pass the volume-free digest first.
It verifies that the volume-free image is eligible, while an image declaring
a volume and a missing digest are refused. It launches no Build container.

### Select personal sender jobs

The optional `personalSenders` declaration is part of the [pinned sender
configuration](dedicated-provider-sender.md#personal-macos-receivers). The
local Host starts each selected sender as a separate user launchd job for
the installation account. Each receiver requires its own committed
dispatch database authority. Ordinary local setup can start with provider
actions disabled. Installed positive and denial exercises for the complete
single-account path remain pending.

### Select separate author and reviewer routes

A version 3 reviewed imported Build can pin an optional `reviewer`
object in its Build policy. Set `recipient` to the provider registration,
`model` to its exact model and `qualifiedEvidence` to its qualification
digest. The top-level route selects a dedicated metered author. The
reviewer uses a distinct dedicated subscription route with included
usage only. The shared grant deadline must fit both routes. In this
configuration `maximumUsd` equals twice the metered author's per-call
maximum. The protected verifier remains local.

The persisted workflow binds both route qualifications and recipients.
Author revision uses the original author route, and review revision uses
the original reviewer route. The parent checks both workspace permissions
and funding classes before scheduling. Each child checks its own
qualification, claim and settlement. The legacy single-route policy still
applies when no reviewer is selected. Live mixed-route verification is
pending and the registered-app credit dependency remains open.

### Reconcile a stage before continuing

A replacement author handoff rechecks the retained author under the PostgreSQL
scheduler lock. A late observed result, retained output, or altered reservation
blocks transport even when renewal already passed admission.

The scheduler checks the exact terminal settlement of every earlier effect
the next stage depends on, including original effects before a revision.
A terminal provider response with unknown consumption retains its hold.
A conflicting execution receipt prevents dependent dispatch or Worker
handoff, even if the earlier job still displays a completed state. Reconcile
the original dispatch through the existing accounting interface before
proceeding. The local verification step checks the same stage evidence
before accepting the candidate.

The Worker checks predecessors when admitting and preparing a child and
when reading launch authority. The dedicated sender also checks its one-use
permit and current dispatch authority under the scheduler lock. Live
activation requires an independently qualified sender and current funding
and entitlement evidence.

### Private candidate export

Use `candidate show TASK RUN` to read accepted candidate metadata for an
imported issue. The Worker rechecks the review and contributing settlements
at response handoff. Native draft publication retains its separate
eligibility and approval controls.

On a direct private loopback listener,
`confluxor local --profile confluxor-production --json run export-intent OPERATION`
reads an accepted remote Build through the existing intent review authority.
The CLI requires a trusted private loopback connection before it sends the
export request.
It returns the pinned Git base commit and tree, ordinary Git file mode
`100644`, review evidence and the exact version 1 diff bytes in base64.
Verify the decoded SHA-256 against `evidence.diffDigest`. The diff starts with
little-endian 32-bit version and path count, then contains each .NET
length-prefixed UTF-8 path and two little-endian signed lengths followed by
the corresponding before and after bytes. A length of −1 means absence.
Remote delivery requires separate checks of Git preimages, file modes, the
resulting tree, independent review and delivery authority.

The standalone `tests/independent/engineering/test_cli_export_tls.py`
regression takes a staged `confluxor.dll` and a private fixture directory.
It serves a synthetic export over loopback HTTPS using an explicitly
pinned self-issued fixture certificate. The real CLI checks membership,
preserves the exported bytes, and refuses an unrelated anchor before
sending an HTTP request. The fixture leaves trust stores untouched and
preserves the CLI's offline revocation policy.

The standalone macOS `ManagementLoopbackHostChecks.cs` regression takes an
absolute fixture content directory. It checks that the Worker-style explicit
host builder starts and serves a request on an ephemeral IPv4 loopback port.
The qualified imported Build regression independently calls the same export
projection and durable response delivery code with a synthetic actor. It
requires Docker with the pinned images cached, PostgreSQL client tools, Git,
OpenSSL and a verified owner-private directory for
`CONFLUXOR_QUALIFIED_FIXTURE_CUSTODY`. Run
`python3 -I -B tests/independent/v08/test_qualified_imported_runtime.py -v`.

For an imported issue, export requires the accepted staged artifact, distinct
author and reviewer dispatches, and a durable reviewer accept record for the
exact task, run and diff digest. The Worker reads those records and the exact
terminal settlements in one database snapshot. It repeats the checks under
the response delivery lock before sending the prepared bytes. A missing or
contradictory stage settlement withholds export even after local verification
completes. Recorded models in stage context receipts and provider dispatch
bindings must match the corresponding stage grant. For a revised candidate,
the original settlements and the first reviewer's recorded revision request
must also match. Inspection of a
single-author result remains available through the review view.

The pinned remote version 3 proposal can grant individual CLI source and
onboarding documentation files. An independent Python regression needs an
individual write grant and a source policy that proves the path was absent at
the pinned commit. Capture also checks the full pinned Git tree for
case-insensitive path collisions and tracked non-directory ancestors.
Existing tests, test enrollment and verifier commands
remain protected. Additive files require separate review before enrollment.

A provider configuration read does not qualify a sender, establish funding,
or authorize inference. A failed authority or qualification check leaves the
inference or publication boundary closed. Supply the missing approved input
through its existing enrollment path before enabling effects.

### Protected qualification reads

The registered ChatGPT model catalog has a 1 MiB response limit at both
transport and parser. The OAuth discovery, keys, and token endpoints retain
their 128 KiB limit. An oversized response fails closed. The model check
reports bounded failure categories without logging response content.

Before creating an intent, an operator can verify the exact deployment-pinned
remote source with the Worker command below. Use the enrolled workspace,
repository and principal UUIDs, the SHA-256 of the deployed source policy,
and an independently observed tree SHA for the approved branch tip.

```text
Confluxor.Worker verify-protected-remote-source POLICY_DIRECTORY PRIVATE_SCRATCH_DIRECTORY POLICY_SHA256 WORKSPACE_UUID REPOSITORY_UUID PRINCIPAL_UUID EXPECTED_TREE
```

The verifier authenticates both configured read credentials as the enrolled
actor. It uses the Issues grant for repository metadata and the Contents
grant for branch refs and the Git fetch. It checks the pinned HTTPS peer
and compares the fetched tree. The verifier logs only fixed operation names
and HTTP status codes for API reads. It discards scratch objects after the check.
The check creates no intent or source artifact and cannot authorize dispatch.

The installed model catalogue check binds its observation to the protected
registration host and exact current app grant. A pending refresh, changed
grant, or expired grant invalidates the observation. Catalogue visibility
does not grant dispatch authority. The current gateway loader and receiver
still require the configured signed qualification.

The signed provider-managed personal subscription route can supply both
author and reviewer for an imported Build. Each role still receives its
own dispatch and the engine still performs protected verification. Managed
subscription routes continue to require the approved entitlement window.

### Recovering a sealed Build after source registration changes

Disabling or re-enabling a work source invalidates its local task projections.
A refreshed upstream issue can therefore have a different local revision even
when its contents and local assignment are unchanged.

For an accepted and sealed personal imported Build, the pinned execution
renewal can carry `currentTaskRevision`, `providerIssueRevision` and
`instructionSha256` together. Compute the digest over the exact UTF-8
instruction in the accepted authenticated issue observation, preserving
whitespace. Use the issue title when the description is blank. Check the
fresh installed projection against that observation and use its current
local revision in the renewal. These fields accompany the original task
revision, identity, request digest, Build policy and source seal.

The Worker requires a fresh, visible source and the same local assignment,
repository connection, provider revision and instruction digest. The
scheduler records the proof with the accepted run and checks the current
projection again at execution and publication boundaries. A changed source
policy, missing seal, conflicting prior job or unverifiable projection
blocks recovery. The captured source and accepted revision remain the
inputs to the independent verifier and native draft manifest.

If the local projection advances again after the author checkpoint, pin the new
local revision in the current renewal. Source acquisition compares the accepted
intent, provider issue revision, instruction and seal with the checkpoint and
checks the current assignment and projection before scheduling.

The offline check is
`dotnet run --project tests/independent/accepted-task-projection`.
It exercises proof persistence and refusal on scope or content drift.

If an author dispatch became uncertain after an earlier lease renewal, its
qualification can differ from the one in the frozen Build. Keep the Build's
original catalogue and credential digest in `continuity`. Set
`authorRecovery.previousQualification` to the durable author dispatch's
qualification. The Worker authenticates the frozen Build predecessor and
checks the consumed permit for the retained author. Before admitting or
sending a replacement, scheduling and sender authority independently
match the author qualification to the durable dispatch and verify the
original run and reservations. The original attempt and its reservations
remain open for reconciliation.
