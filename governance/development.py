"""Profile-aware local development integrity and mandatory pre-release gate.

The strict integrity evaluator and GitHub approval implementation remain unchanged.
This is repository development tooling, never an Confluxor runtime policy input.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrity import RUNNERS, commit_tree, worktree, changes, git, unique_fields

PRIVATE = "private-v1-autonomous"


def profile(repo):
    path = repo / "governance/development-profile.json"
    if not path.exists():
        return "strict"
    if path.is_symlink():
        raise ValueError("development profile must be a regular repository file")
    value = json.loads(path.read_text(), object_pairs_hook=unique_fields)
    if value.get("schema") != 1 or value.get("profile") not in {PRIVATE, "strict"}:
        raise ValueError("unknown development profile")
    if value["profile"] == PRIVATE and (value.get("repository") not in {"mmeshref/orchestrix", "mmeshref/confluxor"}
            or value.get("authority") != "repository-owner-standing-directive-2026-12-04"
            or value.get("expires") != "v1-pre-public-release"
            or value.get("remote_verification") != "disabled"):
        raise ValueError("invalid private V1 authorization boundary")
    return value["profile"]


def immutable_violations(repo, base, head, working, revision):
    immutable = {"LICENSE"}
    immutable.update(p for p in base if p.startswith("src/Orchestrix.Persistence.PostgreSql/Migrations/Sql/")
                     and p.endswith(".sql"))
    bad = []
    for path in sorted(immutable):
        if path not in base:
            continue
        if working:
            file = repo / path
            if any(parent.is_symlink() for parent in (file, *file.parents) if parent != repo and repo in parent.parents) or not file.is_file() or file.read_bytes() != git(repo, "show", f"{revision}:{path}"):
                bad.append(path)
        elif head.get(path) != base[path]:
            bad.append(path)
    return bad


def strict_baseline_hashes(manifest):
    hashes = dict(manifest["sha256"])
    approved = manifest.get("approvedReplacements", {})
    # Each V11 exception binds an original hash and the independently approved exact change.
    permitted = {
        ".github/workflows/offline-regression.yml": (
            "608f1ff002ab516fafb26d3865b68300a659c5a4e19c637209cd2254e7ff0c9c",
            {
                "sha256": "95d1c150e7149020bd8e3aee01020c86b57ecb85b6dd7312908fcd8a3873c68f",
                "approvalManifestSha256": "1508ec531124229c1a1a0b2df71ae6fd2cc05719cd813f8909cc2035e164d306",
            },
        ),
        "governance/integrity.py": (
            "3682f3cf23d58935e3ac6446d3f74f62ef3afdd2219ac2c8828866c4cf4551cf",
            {
                "sha256": "51a3f7e84d7fbac48410d17caa17e50a4a2cfe578ab4465cf695746af6c765bd",
                "approvalPatchSha256": "a45c662fc64d9f834e485fc67cc5b61686ccab4f73cbf29608e25bb2246898ed",
            },
        ),
    }
    for path, replacement in approved.items():
        if permitted.get(path) != (hashes.get(path), replacement):
            raise ValueError("strict replacement differs from the exact approved V11 change")
        hashes[path] = replacement["sha256"]
    # Preserve the original baseline, V11 independent approvals and the 27 December
    # restoration hashes. The refresh still needs exact sign-off before merge.
    owner_approved = manifest.get("ownerApprovedReplacements")
    # Pin the prior publisher, the scheduled refresh and the head result implementation.
    permitted_owner = {
        "governance/integrity.py": {
            "predecessorSha256": "51a3f7e84d7fbac48410d17caa17e50a4a2cfe578ab4465cf695746af6c765bd",
            "sha256": "9723c1a99fd30ab7af78b4a47ce14c6dd1cf13b3802162799f7343ee768e84fd"
        },
        "governance/github_gate.py": {
            "predecessorSha256": "d5b0ce85e9846cc08211ae712724dc6a3dcf5f3f7e9c1622acde9b6032ef0b31",
            "previousPublisherSha256": "d6a4931ece486833f51050c00399e35a535cd317b5cb02cf4a97a045eaeaeb98",
            "scheduledRefreshSha256": "c9112d4a6e22c6b726063c6f0f25c01cdd62e627440c7a14127d006a64f9aaa7",
            "unprotectedHeadSha256": "7fa2d2221f12824d94bee972204c31905461c61b125ddee803720cbe25828936",
            "sha256": "473b348245910a68988ed9ef464d265717094a39d780e3be9a794d00c747931d"
        },
        ".github/workflows/test-integrity.yml": {
            "predecessorSha256": "119612d9103c26895c5bfd8328c0faf358421f398041579763fde56adbec61e0",
            "previousPublisherSha256": "70b4d9e257b400d6145ee4cd9e3577835e841c4b64fabbd16caea54819b976dc",
            "sha256": "a7445d977abe342038583c7a2cd8787b560502b19d207d48b85070aeed7551a9"
        },
        ".github/workflows/offline-regression.yml": {
            "predecessorSha256": "95d1c150e7149020bd8e3aee01020c86b57ecb85b6dd7312908fcd8a3873c68f",
            "sha256": "dc1c7c2c7b7bb88e5b4d2341fa5f918bc0575e54b93a4090581666c0ce5db117"
        }
    }
    if owner_approved is not None:
        if owner_approved != permitted_owner:
            raise ValueError("strict replacement differs from the exact owner-approved CI restoration")
        for path, replacement in owner_approved.items():
            if hashes.get(path) != replacement["predecessorSha256"]:
                raise ValueError("strict owner-approved replacement predecessor differs")
            hashes[path] = replacement["sha256"]
    return hashes


def readiness(repo):
    """Inspect local cutover inputs; never attest acceptance or activate controls."""
    head, tree = git(repo, "rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines()
    clean = not git(repo, "status", "--porcelain=v1", "--untracked-files=all").strip()
    mode = profile(repo)
    manifest_path = repo / "governance/strict-v1/baseline.json"
    manifest = json.loads(manifest_path.read_text(), object_pairs_hook=unique_fields)
    files = []
    for name, expected in sorted(strict_baseline_hashes(manifest).items()):
        path = repo / name
        if Path(name).is_absolute() or ".." in Path(name).parts or not path.resolve().is_relative_to(repo):
            raise ValueError("invalid strict baseline path")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        files.append({"path": name, "expectedSha256": expected, "actualSha256": actual,
                      "matchesPreservedHash": actual == expected,
                      "matchesCandidate": path.read_bytes() == git(repo, "show", f"{head}:{name}")})
    if not files:
        raise ValueError("strict baseline inventory is empty")
    # Use the canonical list entry point. This selects registrations without running suites.
    command = [sys.executable, "-I", "-B", "scripts/verify-v02.py", "--cumulative", "--list"]
    listing = subprocess.run(command, cwd=repo, check=True, capture_output=True, text=True).stdout
    lines = listing.splitlines()
    ids = [line.split()[0] for line in lines if line.strip()]
    if not ids or len(ids) != len(lines) or len(set(ids)) != len(ids):
        raise ValueError("missing or duplicate cumulative inventory entries")
    blockers = ["predecessor-acceptance-unverified", "evidence-provenance-unverified",
                "strict-local-enforcement-unverified", "exact-candidate-verification-unverified",
                "source-artifact-correspondence-unverified", "independent-freeze-approval-unverified"]
    if mode != "strict":
        blockers.append("strict-profile-not-active")
    if not clean:
        blockers.append("uncommitted-source")
    if not all(row["matchesPreservedHash"] and row["matchesCandidate"] for row in files):
        blockers.append("strict-baseline-mismatch")
    return {"schema": 1, "status": "preparation-only", "candidate": {"commit": head, "tree": tree},
            "clean": clean, "profile": mode,
            "strictBaseline": {"source": manifest["baseline"],
                               "manifestSha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                               "files": files},
            "cumulativeInventory": {"command": command, "ids": ids, "entries": lines,
                                    "sha256": hashlib.sha256(listing.encode()).hexdigest()},
            "remoteState": "not-inspected", "remoteEnforcement": "pending-v13", "blockers": blockers,
            "freezeEligible": False, "releaseAuthorized": False}


def release_check(repo, evidence, *, snapshot=None, remote_required=True):
    if profile(repo) != "strict":
        raise ValueError("public release blocked: restore strict development governance first")
    if git(repo, "status", "--porcelain=v1", "--untracked-files=all").strip():
        raise ValueError("release candidate must have a clean committed working tree")
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    # Bind governance to the receipt's actual commit, even if index flags hide local changes.
    for name in ("governance/development-profile.json", "governance/strict-v1/baseline.json"):
        if (repo / name).read_bytes() != git(repo, "show", f"{head}:{name}"):
            raise ValueError("release governance must match the committed candidate")
    baseline = json.loads((repo / "governance/strict-v1/baseline.json").read_text())
    for name, digest in strict_baseline_hashes(baseline).items():
        if (hashlib.sha256((repo / name).read_bytes()).hexdigest() != digest
                or (repo / name).read_bytes() != git(repo, "show", f"{head}:{name}")):
            raise ValueError("strict implementation differs from preserved baseline; independent re-review required")
    if evidence is None:
        raise ValueError("independent strict-enforcement verification receipt is required")
    receipt = json.loads(evidence.read_bytes() if snapshot is None else snapshot, object_pairs_hook=unique_fields)
    if (receipt.get("candidate") != head or receipt.get("profile") != "strict"
            or receipt.get("result") != "verified"
            or not all(isinstance(receipt.get(key), str) and receipt[key].strip() for key in ("reviewer", "implementer"))
            or receipt.get("reviewer") == receipt.get("implementer")
            or not receipt.get("evidence_reference")
            or receipt.get("remote_enforcement_verified") is not remote_required):
        raise ValueError("independent receipt is missing, stale or incomplete")
    # Receipt provenance and human public-release authorization are separate mandatory controls.
    return {"profile": "strict", "candidate": head, "status": "ready-for-operator-release-review"}


def strict_transition_scope(repo, baseline, revision, tree, delta, owner_approval):
    """Construct the only scope an authenticated transition receipt may authorize."""
    scope = json.dumps(delta, sort_keys=True, separators=(",", ":")).encode()
    return {"repository": repo, "base": baseline, "commit": revision, "tree": tree,
            "protectedDeltaSha256": hashlib.sha256(scope).hexdigest(),
            "ownerApprovalSha256": owner_approval}


def verify_strict_transition(repo, baseline, delta, packet, owner_approval):
    from acceptance_gate import (
        REPOSITORY, TRUST_FILE, authorized_trust, digest, is_digest, require, signed_evidence, trusted_github_cli,
    )

    require(is_digest(owner_approval), "pin the independently reviewed exact owner approval")
    approved_policy = os.environ.get("CONFLUXOR_STRICT_TRANSITION_TRUST_SHA256")
    adoption = os.environ.get("CONFLUXOR_STRICT_TRANSITION_TRUST_COMMIT", "")
    require(is_digest(approved_policy) and len(adoption) == 40
            and all(char in "0123456789abcdef" for char in adoption),
            "pin the owner-approved trust policy and its exact adoption commit")
    require(not git(repo, "status", "--porcelain=v1", "--untracked-files=all").strip(),
            "protected transition requires a clean exact candidate")
    revision, tree = git(repo, "rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines()
    require(changes(commit_tree(repo, baseline), commit_tree(repo, revision)) == delta,
            "protected transition input is not the exact committed delta")
    def accepted_main():
        ref = json.loads(subprocess.check_output(
            [str(trusted_github_cli()), "api", "--hostname", "github.com",
             f"repos/{REPOSITORY}/git/ref/heads/main"], cwd=repo, timeout=20), object_pairs_hook=unique_fields)
        require(ref.get("ref") == "refs/heads/main" and ref["object"].get("type") == "commit",
                "cannot establish the current accepted main commit")
        oid = ref["object"]["sha"]
        require(len(oid) == 40 and all(char in "0123456789abcdef" for char in oid),
                "accepted main did not return an exact commit ID")
        return oid

    main = accepted_main()
    git(repo, "merge-base", "--is-ancestor", adoption, main)
    git(repo, "merge-base", "--is-ancestor", adoption, revision)
    parents = git(repo, "rev-list", "--parents", "-n", "1", adoption).decode().split()
    require(len(parents) == 2 and parents[0] == adoption, "trust adoption requires a single-parent commit")
    paths = git(repo, "diff-tree", "--no-renames", "--no-commit-id", "--name-status", "-r",
                parents[1], adoption).decode().splitlines()
    require(paths in ([f"A\t{TRUST_FILE}"], [f"M\t{TRUST_FILE}"]),
            "approved adoption commit must change only the trust policy")
    require(digest(git(repo, "show", f"{adoption}:{TRUST_FILE}")) == approved_policy,
            "owner-pinned adoption commit does not contain the approved public trust policy")
    policy = authorized_trust(repo, "freeze", revision)
    require(main == accepted_main() and digest(policy) == approved_policy,
            "accepted main or active trust changed or differs from the approved policy")
    pin = approved_policy
    receipt, repository = signed_evidence(packet, packet.with_name("acceptance-trust.json"), pin)
    scope = strict_transition_scope(REPOSITORY, baseline, revision, tree, delta, owner_approval)
    require(repository == REPOSITORY and set(receipt) == {
        "schema", "phase", "scope", "trustPolicySha256", "issuedUtc", "expiresUtc"
    } and receipt["schema"] == 1 and receipt["phase"] == "strict-protected-transition"
        and receipt["scope"] == scope and receipt["trustPolicySha256"] == pin,
        "signed transition does not authorize this exact protected delta")
    now = datetime.now(timezone.utc)
    require(datetime.fromisoformat(receipt["issuedUtc"]) <= now < datetime.fromisoformat(receipt["expiresUtc"]),
            "signed protected transition is expired or not started")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "freeze", "release", "readiness"))
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--base")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--head")
    target.add_argument("--worktree", action="store_true")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--acceptance-packet", type=Path)
    parser.add_argument("--trust-policy", type=Path)
    parser.add_argument("--trust-policy-sha256")
    args = parser.parse_args()
    try:
        repo = args.repo.resolve()
        mode = profile(repo)
        if args.action == "readiness":
            print(json.dumps(readiness(repo), indent=2))
            return 0
        if args.action in {"freeze", "release"}:
            from acceptance_gate import check, read_bytes
            if profile(repo) != "strict":
                raise ValueError("public release blocked: restore strict development governance first")
            if args.evidence is None:
                raise ValueError("independent strict-enforcement verification receipt is required")
            snapshot = read_bytes(args.evidence, 128 * 1024)
            readiness_result = release_check(repo, args.evidence, snapshot=snapshot,
                                             remote_required=args.action == "release")
            if not (args.acceptance_packet and args.trust_policy and args.trust_policy_sha256):
                raise ValueError("signed exact-candidate acceptance packet and owner-pinned trust policy are required")
            head = readiness_result["candidate"]
            tree = git(repo, "rev-parse", f"{head}^{{tree}}").decode().strip()
            print(json.dumps(check(repo, args.action, args.acceptance_packet, args.trust_policy,
                                   args.trust_policy_sha256, (head, tree), snapshot), indent=2))
            return 0
        if not args.base or not (args.head or args.worktree):
            parser.error("check requires --base and either --head or --worktree")
        base = commit_tree(repo, args.base)
        head = None if args.worktree else commit_tree(repo, args.head)
        # Retain private-profile protection across the mechanical project moves.
        if mode == PRIVATE:
            observed_paths = (git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
                              .decode().split("\0") if args.worktree else head)
            renamed_runners = {
                "tools/confluxorhost/confluxorhost.cs",
                "src/confluxor.persistence.postgresql/portableverificationaccess.cs",
            }
            portable_directories = ("tools/confluxorhost/tests/", "tools/confluxorhost/verification/")
            names = {path.casefold() for path in (*base, *observed_paths)}
            RUNNERS.update(renamed_runners | {name for name in names if name.startswith(portable_directories)})
        if args.worktree:
            head = worktree(repo, base, args.base)
        delta = changes(base, head)
        violations = immutable_violations(repo, base, head, args.worktree, args.base)
        invalid = any(item["after"] and item["after"]["mode"] not in {"100644", "100755"} for item in delta)
        transition_approved = False
        packet = os.environ.get("CONFLUXOR_STRICT_TRANSITION_PACKET")
        if mode == "strict" and delta and args.worktree and not (violations or invalid) and packet:
            earlier = git(repo, "rev-parse", f"{args.base}^{{commit}}").decode().strip()
            verify_strict_transition(repo, earlier, delta, Path(packet),
                                     os.environ.get("CONFLUXOR_STRICT_TRANSITION_OWNER_SHA256"))
            transition_approved = True
        disposition = ("standing-development-authorization" if mode == PRIVATE else
                       "exact-independent-transition-authorized" if transition_approved else "strict-review-required")
        print(json.dumps({"profile": mode, "protected_changes": delta, "immutable_violations": violations,
                          "disposition": disposition}, indent=2))
        return int(bool(violations) or invalid or (mode == "strict" and bool(delta) and not transition_approved))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"Development governance rejected: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
