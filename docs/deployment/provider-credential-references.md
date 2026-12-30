# Inspecting enrolled gateway credential references

A deployment using the POSIX provider credential epoch can publish the public selections of its running, qualified gateway catalog through the existing installation API. Each reference binds a provider to the installation. Its receipt binds the selected private custody version, current credential epoch and signed route qualification. The public view uses an opaque recipient identifier. A credential rotation keeps the provider reference stable and changes the receipt, including when the operator reactivates earlier credential bytes.

## Viewing and checking a selection

Grant `installation.credentials.read` and `installation.providers.read` to the installation actor. The identity token also needs `platform:credentials:read` and `platform:providers:read`. Selection validation additionally requires `installation.credentials.validate` and `platform:credentials:validate`. Neither installation role nor workspace administrator status grants these permissions on its own.

| Operation | API | Engineer CLI |
| --- | --- | --- |
| Read the bounded current inventory | `GET /api/v1/platform/credential-references` | `platform credentials` |
| Read an enrolled reference | `GET /api/v1/platform/credential-references/{ref}` | `platform credential REF` |
| Validate an exact current selection | `POST /api/v1/platform/credential-references/{ref}/operations` | `platform validate-credential OPERATION REF VERSION RECEIPT` |
| Verify exact local custody | `POST /api/v1/platform/credential-references/{ref}/custody-verification` | `platform verify-credential-custody OPERATION REF VERSION RECEIPT` |

The inventory contains at most 16 references. A selection reports the provider, mechanism, permitted purposes, recipient identifier, public version UUID, owner, receipt and signed route qualification timestamps. Instrument-issuer bearer credentials have a different purpose from direct gateway bearer credentials. `state=enrolled` describes the selected public declaration. The independent credential qualification and credential expiry fields are null and upstream validity is unknown. A missing private envelope can prevent inference while its public selection remains visible.

Send `{"operation":"<UUID>","action":"validate-selection","expectedVersion":"<UUID>","expectedReceipt":"<64 lowercase hexadecimal characters>"}` to validate a reference. An exact match returns the same version and receipt with `state=selection-validated`. Repeating the read-only check records a new authority and disclosure decision. A stale version or receipt returns HTTP 409. Every successful disclosure holds the installation grant and the selected provider credential epoch through the response handoff. The query reads public configuration only. It never contacts the provider.

## Verifying exact local custody through management

The custody operation additionally requires the distinct `installation.credentials.verify-custody`
grant and `platform:credentials:verify-custody` token scope, alongside both existing read permissions.
Send the same expected reference, version and receipt with `action=validate-custody` to
`custody-verification`. The Worker verifies the selected private envelope's commitment, bound
gateway and token structure while holding the provider epoch. It returns the exact version and
receipt with `state=custody-verified` and `upstreamValidity=unknown`. An unavailable or invalid
envelope gets an empty 503. A stale selection gets an empty 409. Read and selection-validation
authorization does not confer this custody permission. In Admin, the separate **Verify local credential custody** button is
available for the exact current selection after both read grants and the custody grant are verified.
The browser sends only the opaque reference operation, public version and receipt.

## Checking private custody locally

The local credential operator can independently verify the private envelope against the exact selected version and its keyed commitment. Use the existing protected epoch, deployment manifest and credential directory.

```sh
dotnet Confluxor.Worker.dll provider-credential-version verify-active \
  "$CUSTODY_DIRECTORY" "$EPOCH_FILE" "$EPOCH_SHA256" "$PROVIDER_MANIFEST" "$PROVIDER_ID" "$VERSION_UUID"
```

This command tests file custody and cryptographic identity under the provider epoch lock. Successful verification prints `provider-custody-version-verified`. It never returns an envelope or commitment. The operator still stages replacement versions independently, requests the approved fence, obtains independent transition evidence and activates or rolls back using the established credential epoch procedure. Remote custody verification only observes the deployed private version. Rotation and upstream authentication retain their own authority. Provider-side sign-in, issuer revocation and upstream credential validity need their separately authorized operator procedures.

## ChatGPT OAuth certificate revocation

The native macOS chain evaluator may return unknown revocation status for a
CRL-only issuer even when ordinary TLS succeeds. On Linux, the offline revocation
mode of this transport leaves it unknown for every issuer without a cached list.
The default transport stays fail-closed and makes no outbound list request.

An installation can let the Worker answer revocation itself. This adds outbound
HTTP traffic to the certificate issuer, so it is off until the operator selects
it for the OAuth credential commands:

```sh
export CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD=enabled
```

Any other value is rejected, and so is combining it with the pinned profile
below. When it is enabled, and every other platform check passed and only
revocation is unknown, the Worker
downloads the list that each certificate below the root names, over plain HTTP on port 80, and checks the
issuer's signature, the dates, the scope and the serial number. All other
platform refusals stand.

- **Refresh:** lists are read again for each connection and never stored. There
  is nothing to pin, renew or export.
- **Offline or expired:** without a current list for every certificate the
  connection is refused before its request, and the saved credential stays.
  Sign-in opens two connections, for the token exchange and the signing keys. If
  the lists become unavailable between them, the code is already used. In both
  cases sign in again. A refused refresh sends nothing but leaves its pending
  marker, and the owner must reauthorize.
- **Limits:** five seconds for all lists of a connection and 8 MiB for each. No
  proxy or redirect is used. The Worker must be able to reach the issuer's list
  address.

An authorized deployment can instead select the versioned native revocation
profile for OAuth credential commands by pinning all four inputs:

- `CONFLUXOR_CHATGPT_OAUTH_TRUST_ANCHOR_DER` and
  `CONFLUXOR_CHATGPT_OAUTH_TRUST_ANCHOR_SHA256`
- `CONFLUXOR_CHATGPT_OAUTH_CRL_BUNDLE_PEM` and
  `CONFLUXOR_CHATGPT_OAUTH_CRL_BUNDLE_SHA256`

Use one independently approved DER root and a current issuer-signed PEM CRL
bundle covering the chain. Use canonical paths in operator-controlled custody.
Refresh and independently pin the bundle before its earliest expiry and after
the issuer changes chain. This profile does not download trust inputs, change
global trust, or continue after a missing export or failed check. Pin the
reviewed hybrid library using the existing native library controls. A bridge
without `ox_curl_transfer_revocation_v1` cannot serve this profile.

The selected profile still checks the actual peer hostname and chain, TLS 1.3,
X25519MLKEM768, and a fresh connection. OpenSSL verifies the CRLs in that
connection's trust context. Unavailable, invalid, stale or revoked results
fence transmission. Only the exact OpenAI OAuth endpoints are eligible.
The profile does not change inference, work-source or database transports.
