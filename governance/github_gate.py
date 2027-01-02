"""Trusted GitHub Actions entry point. Fetch candidate Git objects without a checkout."""

from base64 import b64encode
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrity import APPROVAL_PREFIX, CHECK, OID, approval_scope, authorised, changes, commit_tree, git


TARGET_CHECKS = {"main": CHECK, "dev": "Orchestrix dev test integrity"}
PUBLISHER_APP = "mmeshref-orchestrix-integrity"
NO_PROTECTED_CHANGES = "No protected paths changed."


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api(path, token, *, method="GET", body=None):
    request = Request(
        "https://api.github.com" + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with build_opener(NoRedirect).open(request, timeout=25) as response:
        return json.load(response)


def pages(path, token, **filters):
    for page in range(1, 101):
        query = urlencode(dict(filters, per_page=100, page=page))
        entries = api(f"{path}?{query}", token)
        yield from entries
        if len(entries) < 100:
            return
    raise ValueError("GitHub pagination bound exceeded")


def get_objects(repo, number, target, token, directory):
    if target not in TARGET_CHECKS:
        raise ValueError("unsupported target branch")
    basic = b64encode(f"x-access-token:{token}".encode("ascii")).decode("ascii")
    config = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
        "GIT_CONFIG_VALUE_0": "Authorization: Basic " + basic,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    subprocess.run(["git", "init", "--quiet", "--bare", "--template=", str(directory)], check=True)
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"PUBLISHER_TOKEN", "READER_TOKEN"}}
    subprocess.run(
        ["git", "--no-replace-objects", "-C", str(directory), "-c", "http.followRedirects=false",
         "fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "--depth=1",
         f"https://github.com/{repo}.git", "refs/heads/main:refs/source/trusted",
         f"refs/heads/{target}:refs/source/base",
         f"refs/pull/{number}/head:refs/source/head",
         f"refs/pull/{number}/merge:refs/source/merge"],
        env={**environment, **config}, check=True,
    )
    return tuple(git(directory, "rev-parse", ref).strip().decode("ascii")
                 for ref in ("refs/source/trusted", "refs/source/base", "refs/source/head", "refs/source/merge"))


def pull_snapshot(pr, repo_id, number):
    target = pr["base"]["ref"]
    if (pr["base"]["repo"]["id"] != repo_id or target not in TARGET_CHECKS
            or pr["number"] != number or pr["state"] != "open"):
        raise ValueError("pull request must be open and target this repository's main or dev branch")
    if pr["mergeable"] is not True or not pr["merge_commit_sha"]:
        raise ValueError("GitHub has no mergeable test result for this pull request")
    base, head, merge = pr["base"]["sha"], pr["head"]["sha"], pr["merge_commit_sha"]
    if not all(isinstance(oid, str) and OID.fullmatch(oid) for oid in (base, head, merge)):
        raise ValueError("invalid commit object ID")
    return pr["id"], target, base, head, merge, pr["user"]["id"]


def trigger_pull_request(event, event_name, repo_id):
    """Accept only trusted event metadata. No candidate artifacts or checkout."""
    if event_name == "workflow_dispatch":
        return int(event["inputs"]["pull_request"]), None
    if event_name == "pull_request_target":
        pr = event["pull_request"]
        if pr["base"]["ref"] != "main" or pr["base"]["repo"]["id"] != repo_id:
            raise ValueError("unexpected pull_request_target scope")
        return int(event["number"]), None
    if event_name == "workflow_run":
        run = event["workflow_run"]
        prs = run["pull_requests"]
        if (event["action"] != "completed" or run["event"] != "pull_request"
                or run["path"] != ".github/workflows/offline-regression.yml"
                or run["repository"]["id"] != repo_id or len(prs) != 1):
            raise ValueError("unexpected or ambiguous upstream run")
        pr = prs[0]
        if (pr["base"]["ref"] not in TARGET_CHECKS or pr["base"]["repo"]["id"] != repo_id
                or pr["head"]["sha"] != run["head_sha"]):
            raise ValueError("unexpected upstream branch or head")
        return int(pr["number"]), (pr["id"], pr["base"]["ref"], pr["base"]["sha"], pr["head"]["sha"])
    raise ValueError("unsupported event")


def assert_trusted_main(prefix, reader):
    if api(f"{prefix}/git/ref/heads/main", reader)["object"]["sha"] != os.environ["GITHUB_SHA"]:
        raise MergeTransition("trusted main advanced; reevaluate from current main")


def await_merge_snapshot(pr_path, reader, repo_id, number):
    # GitHub calculates mergeability asynchronously after a new PR or push.
    for attempt in range(8):
        if attempt:
            time.sleep(2)
        pr = api(pr_path, reader)
        if pr.get("mergeable") is not None:
            return pull_snapshot(pr, repo_id, number)
    raise ValueError("GitHub has not computed the test merge yet")


def protected_merge_changes(objects, base, head, merge):
    headers = git(objects, "cat-file", "commit", merge).split(b"\n\n", 1)[0].splitlines()
    parents = [line[7:].decode("ascii") for line in headers if line.startswith(b"parent ")]
    if parents != [base, head]:
        raise ValueError("test merge does not bind the evaluated base and head")
    trusted = commit_tree(objects, base)
    delta = changes(trusted, commit_tree(objects, head))
    if delta != changes(trusted, commit_tree(objects, merge)):
        raise ValueError("test merge and proposed head differ in protected changes")
    return delta


def scope_digest(scope):
    encoded = json.dumps(scope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def owner_signoff(repository, operators, author, scope, reader):
    # Preserve the historical pre-transfer contract. It cannot authorize a
    # sign-off in the transferred repository, nor a target-bound scope.
    legacy = repository == "mmeshref/orchestrix" and "target_ref" not in scope
    if legacy:
        owner = os.environ.get("GITHUB_REPOSITORY_OWNER_ID")
    else:
        owner = os.environ.get("ORCHESTRIX_OWNER_ID")
        if (os.environ.get("GITHUB_REF") != "refs/heads/main"
                or repository != os.environ.get("GITHUB_REPOSITORY")
                or str(scope.get("repository_id")) != os.environ.get("GITHUB_REPOSITORY_ID")
                or str(scope.get("repository_id")) != os.environ.get("ORCHESTRIX_REPOSITORY_ID")
                or scope.get("target_ref") not in TARGET_CHECKS):
            return False
    if (os.environ.get("ORCHESTRIX_FIRST_VERSION_SIGNOFF") != "enabled"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or operators != {author}
            or str(author) != owner
            or str(author) != os.environ.get("GITHUB_ACTOR_ID")
            or os.environ.get("GITHUB_TRIGGERING_ACTOR") != os.environ.get("GITHUB_ACTOR")
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    inputs = event.get("inputs", {})
    reason = inputs.get("signoff_reason", "").strip()
    if not reason or inputs.get("signoff_scope") != scope_digest(scope):
        return False
    if any(not release["draft"] and not release["prerelease"]
           for release in pages(f"/repos/{repository}/releases", reader)):
        return False
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write("\nFirst-version owner sign-off accepted. Reason (JSON):\n\n")
        summary.write("    " + json.dumps(reason, ensure_ascii=True) + "\n")
    return True


def admin_signoff(repository, author, scope, reader):
    """An administrator may approve their own exact protected change, not CI."""
    actor = os.environ.get("GITHUB_ACTOR", "")
    if (os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or repository != os.environ.get("GITHUB_REPOSITORY")
            or str(scope.get("repository_id")) != os.environ.get("GITHUB_REPOSITORY_ID")
            or str(scope.get("repository_id")) != os.environ.get("ORCHESTRIX_REPOSITORY_ID")
            or scope.get("target_ref") not in TARGET_CHECKS
            or str(author) != os.environ.get("GITHUB_ACTOR_ID")
            or os.environ.get("GITHUB_TRIGGERING_ACTOR") != actor
            or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"
            or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", actor)):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    inputs = event.get("inputs", {})
    reason = inputs.get("signoff_reason", "").strip()
    if not reason or inputs.get("signoff_scope") != scope_digest(scope):
        return False
    role = api(f"/repos/{repository}/collaborators/{actor}/permission", reader)
    user = role.get("user") or {}
    if (role.get("permission") != "admin" or user.get("id") != author
            or user.get("type") != "User"):
        return False
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        summary.write("\nExact administrator self-sign-off accepted. Reason (JSON):\n\n")
        summary.write("    " + json.dumps(reason, ensure_ascii=True) + "\n")
    return True


def evaluate(repository, repo_id, number, reader, operators, snapshot, *, window=None):
    prefix = f"/repos/{repository}"
    pr_path = f"{prefix}/pulls/{number}"
    pr_id, target, base, head, merge, author = snapshot
    assert_trusted_main(prefix, reader)

    with tempfile.TemporaryDirectory() as temp:
        objects = Path(temp)
        if get_objects(repository, number, target, reader, objects) != (os.environ["GITHUB_SHA"], base, head, merge):
            raise ValueError("Git refs changed during evaluation")
        delta = protected_merge_changes(objects, base, head, merge)

    if not delta:
        passed, message = True, NO_PROTECTED_CHANGES
    else:
        scope = dict(approval_scope(repo_id, number, pr_id, base, head, delta), target_ref=target)
        review_template = APPROVAL_PREFIX + json.dumps(
            dict(scope, reason="REPLACE WITH THE OPERATOR'S REASON"), indent=2,
        )
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            summary.write(f"Exact scope SHA-256: `{scope_digest(scope)}`\n\n")
            summary.write("### Protected change approval scope\n\n")
            if len(review_template.encode()) <= 60000:
                summary.write("Copy the review body below and replace the reason.\n\n")
                summary.write(f"~~~text\n{review_template}\n~~~\n")
            else:
                summary.write("The review body exceeds the supported size. Split the change.\n")
        reviews = pages(f"{pr_path}/reviews", reader)
        passed = authorised(scope, reviews, operators, author)
        admin_signed = not passed and admin_signoff(repository, author, scope, reader)
        signed = not passed and not admin_signed and owner_signoff(repository, operators, author, scope, reader)
        passed = passed or admin_signed or signed
        if passed and any(
            other["number"] != number and other["head"]["sha"] == head
            for other in pages(f"{prefix}/pulls", reader, state="open", base=target)
        ):
            passed = False
            message = f"An approved head may be used by only one open pull request targeting {target}."
        elif admin_signed:
            message = "Exact protected changes signed off by their verified repository administrator author."
        elif signed:
            message = "Exact protected changes signed off by the repository owner for the first version."
        else:
            message = ("Exact protected changes approved by an authorised operator." if passed
                       else "Protected changes require exact approval. See the trusted job summary.")

        if passed and window is not None:
            window.update(scope=scope, authority="admin" if admin_signed else "owner" if signed else "operator")
    return passed, message


def check_id(repo_id, number, snapshot):
    _, target, base, head, _, _ = snapshot
    return f"{repo_id}:{number}:{target}:{base}:{head}"


def published_runs(repository, commit, target, reader):
    name = TARGET_CHECKS[target]
    query = urlencode(dict(check_name=name, filter="latest", per_page=100))
    result = api(f"/repos/{repository}/commits/{commit}/check-runs?{query}", reader)
    return [run for run in result["check_runs"] if run["head_sha"] == commit and run["name"] == name
            and (run.get("app") or {}).get("slug") == PUBLISHER_APP]


def head_passed(repository, snapshot, reader):
    _, target, _, head, _, _ = snapshot
    return any(run["conclusion"] == "success" for run in published_runs(repository, head, target, reader))


def has_result(repository, repo_id, number, snapshot, reader):
    """Deduplicate only. GitHub still enforces the required check's source app."""
    _, target, _, _, merge, _ = snapshot
    results = [run for run in published_runs(repository, merge, target, reader)
               if run.get("external_id") == check_id(repo_id, number, snapshot)
               and run["status"] == "completed" and run["conclusion"] in ("success", "failure")]
    if not results:
        return False
    # The head is written after the merge result, so that write can be lost alone.
    # A disagreement only causes a fresh evaluation. It never supplies a result.
    if all(run["conclusion"] == "success" and (run.get("output") or {}).get("summary") == NO_PROTECTED_CHANGES
           for run in results):
        return head_passed(repository, snapshot, reader)
    # A temporary head result surviving an interrupted run is never settled.
    return not head_passed(repository, snapshot, reader)


def discover(repository, repo_id, reader):
    prefix = f"/repos/{repository}"
    assert_trusted_main(prefix, reader)
    missing = []
    for item in pages(f"{prefix}/pulls", reader, state="open", sort="updated", direction="desc"):
        if item["base"]["ref"] not in TARGET_CHECKS:
            continue
        number = int(item["number"])
        pr = api(f"{prefix}/pulls/{number}", reader)
        # A GET starts asynchronous merge computation. Revisit pending refs next tick.
        if pr["state"] != "open" or pr.get("mergeable") is not True:
            continue
        snapshot = pull_snapshot(pr, repo_id, number)
        if not has_result(repository, repo_id, number, snapshot, reader):
            missing.append(number)
    return missing


def main():
    repository = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", repository):
        raise ValueError("invalid repository name")
    if os.environ["GITHUB_REF"] != "refs/heads/main":
        raise ValueError("trusted gate must run from main")
    repo_id = int(os.environ["GITHUB_REPOSITORY_ID"])
    reader = os.environ["READER_TOKEN"]
    scheduled = os.environ["GITHUB_EVENT_NAME"] == "schedule"
    if scheduled and sys.argv[1:] == ["--discover"]:
        numbers = discover(repository, repo_id, reader)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"numbers={json.dumps(numbers)}\n")
        return 0
    if repo_id != int(os.environ["ORCHESTRIX_REPOSITORY_ID"]):
        raise ValueError("configured repository ID does not match the running repository")
    operators = {int(value.strip()) for value in os.environ["ORCHESTRIX_OPERATOR_IDS"].split(",")}
    if min(operators) <= 0:
        raise ValueError("authorised human operator IDs are required")
    if scheduled:
        number, expected = int(os.environ["REFRESH_PR"]), None
    else:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        number, expected = trigger_pull_request(event, os.environ["GITHUB_EVENT_NAME"], repo_id)
    if number <= 0:
        raise ValueError("invalid pull request number")
    publisher = os.environ["PUBLISHER_TOKEN"]
    prefix = f"/repos/{repository}"
    snapshot = await_merge_snapshot(f"{prefix}/pulls/{number}", reader, repo_id, number)
    if expected is not None and snapshot[:4] != expected:
        raise ValueError("upstream pull request snapshot is stale")
    # Recheck under the same per-PR lock as normal CI and manual sign-off.
    if scheduled and has_result(repository, repo_id, number, snapshot, reader):
        return 0
    # The per-PR workflow lock excludes a live window. Retire orphaned passes.
    if any(run.get("conclusion") == "success" and
           (run.get("output") or {}).get("summary") == WINDOW_MESSAGE
           for run in published_runs(repository, snapshot[3], snapshot[1], reader)):
        withdraw_head_success(repository, repo_id, number, reader, publisher, snapshot)
    result = 1
    try:
        result = publish(repository, repo_id, number, reader, publisher, operators, snapshot)
    finally:
        if result:
            withdraw_head_success(repository, repo_id, number, reader, publisher, snapshot)
    return result


def run_url(repository):
    return f"https://github.com/{repository}/actions/runs/{int(os.environ['GITHUB_RUN_ID'])}"


def record_on_head(repository, repo_id, number, publisher, snapshot, conclusion, message):
    _, target, _, head, _, _ = snapshot
    name = TARGET_CHECKS[target]
    api(f"/repos/{repository}/check-runs", publisher, method="POST", body={
        "name": name, "head_sha": head, "status": "completed", "conclusion": conclusion,
        "details_url": run_url(repository), "external_id": check_id(repo_id, number, snapshot),
        "output": {"title": name, "summary": message},
    })


def withdraw_head_success(repository, repo_id, number, reader, publisher, snapshot):
    """A refused or unfinished evaluation must not leave an earlier pass on the head."""
    if head_passed(repository, snapshot, reader):
        record_on_head(repository, repo_id, number, publisher, snapshot, "failure",
                       "A later evaluation did not pass. This replaces the earlier result.")


MERGE_WINDOW_SECONDS = 90
WINDOW_MESSAGE = "Temporary protected merge window. Exact approval is being monitored."


class MergeTransition(ValueError):
    """GitHub can drop its test merge before it reports a completed merge."""


def merged_after_transition(repository, repo_id, number, reader, snapshot):
    # Called only after the temporary pass has been retired. Never retry a grant.
    prefix = f"/repos/{repository}"
    identity, target, base, head, tested, author = snapshot
    for attempt in range(3):
        if attempt:
            time.sleep(2)
        pr = api(f"{prefix}/pulls/{number}", reader)
        if (pr["number"] != number or pr["base"]["repo"]["id"] != repo_id
                or (pr["id"], pr["base"]["ref"], pr["head"]["sha"], pr["user"]["id"])
                != (identity, target, head, author)):
            return False
        if pr["state"] == "closed" and pr.get("merged") is True:
            merged = pr["merge_commit_sha"]
            if not isinstance(merged, str) or not OID.fullmatch(merged):
                return False
            actual = api(f"{prefix}/git/commits/{merged}", reader)
            if actual["sha"] != merged or [p["sha"] for p in actual["parents"]] != [base, head]:
                return False
            expected = actual if tested == merged else api(f"{prefix}/git/commits/{tested}", reader)
            return (expected["sha"] == tested and bool(OID.fullmatch(expected["tree"]["sha"]))
                    and actual["tree"]["sha"] == expected["tree"]["sha"])
    return False


def live_window(repository, repo_id, number, reader, operators, snapshot, window):
    """Revalidate authority. Only the synthetic merge ID may vary."""
    prefix = f"/repos/{repository}"
    pr = api(f"{prefix}/pulls/{number}", reader)
    if pr["state"] == "closed" or pr["base"]["sha"] != snapshot[2]:
        raise MergeTransition("pull closed or target advanced")
    assert_trusted_main(prefix, reader)
    if pr["mergeable"] is not True or not pr["merge_commit_sha"]:
        raise MergeTransition("test merge became unavailable during monitoring")
    current = pull_snapshot(pr, repo_id, number)
    if current[:4] != snapshot[:4] or current[5] != snapshot[5]:
        raise ValueError("merge window scope changed")
    if current[4] != snapshot[4]:
        # Verify both parents and the complete protected delta again, including
        # the original authority type. Never copy a prior check to another SHA.
        fresh = {}
        passed, _ = evaluate(repository, repo_id, number, reader, operators, current, window=fresh)
        if not passed or fresh != window:
            raise ValueError("regenerated merge no longer authorised")
        return current
    _, target, _, head, _, author = current
    if any(p["number"] != number and p["head"]["sha"] == head
           for p in pages(f"{prefix}/pulls", reader, state="open", base=target)):
        raise ValueError("ambiguous merge window head")
    scope = window["scope"]
    if window["authority"] == "operator":
        valid = authorised(scope, pages(f"{prefix}/pulls/{number}/reviews", reader), operators, author)
    elif window["authority"] == "admin":
        valid = admin_signoff(repository, author, scope, reader)
    elif window["authority"] == "owner":
        valid = owner_signoff(repository, operators, author, scope, reader)
    else:
        raise ValueError("unknown merge authority")
    if not valid:
        raise ValueError("merge authority withdrawn")
    return current


class WindowExpired(TimeoutError):
    pass


def expire_window(*_):
    raise WindowExpired("protected merge window expired")


def merge_window(repository, repo_id, number, reader, publisher, operators, snapshot, window):
    # GitHub checks have no native TTL. Always supersede the temporary result,
    # including on a lost POST response. Discovery repairs interrupted cleanup.
    deadline = time.monotonic() + MERGE_WINDOW_SECONDS
    current = live_window(repository, repo_id, number, reader, operators, snapshot, window)
    if current is None or time.monotonic() >= deadline:
        return
    # The trusted workflow runs on Linux. Bound slow HTTP and Git calls too.
    transition = False
    previous = signal.signal(signal.SIGALRM, expire_window)
    terminate = signal.signal(signal.SIGTERM, expire_window)
    try:
        signal.setitimer(signal.ITIMER_REAL, max(0.001, deadline - time.monotonic()))
        record_on_head(repository, repo_id, number, publisher, snapshot, "success", WINDOW_MESSAGE)
        while (remaining := deadline - time.monotonic()) > 0:
            time.sleep(min(5, remaining))
            if time.monotonic() >= deadline:
                break
            current = live_window(repository, repo_id, number, reader, operators, current, window)
            if current is None:
                break
    except MergeTransition as event:
        print("Retiring temporary approval:", str(event), file=sys.stderr)
        transition = True
    except WindowExpired:
        pass
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        signal.signal(signal.SIGTERM, terminate)
        record_on_head(repository, repo_id, number, publisher, snapshot, "failure",
                       "Protected merge window closed. Dispatch again for a fresh evaluation.")

    if transition and not merged_after_transition(repository, repo_id, number, reader, snapshot):
        raise ValueError("merge transition could not be confirmed")


def publish(repository, repo_id, number, reader, publisher, operators, snapshot):
    prefix = f"/repos/{repository}"
    _, target, _, _, merge, _ = snapshot
    assert_trusted_main(prefix, reader)
    check_name = TARGET_CHECKS[target]
    details_url = run_url(repository)
    check = api(f"{prefix}/check-runs", publisher, method="POST", body={
        "name": check_name, "head_sha": merge, "status": "in_progress", "details_url": details_url,
        "external_id": check_id(repo_id, number, snapshot),
    })
    try:
        window = {}
        manual = (os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                  and os.environ.get("GITHUB_RUN_ATTEMPT") == "1")
        if manual:
            passed, message = evaluate(repository, repo_id, number, reader, operators, snapshot, window=window)
        else:
            passed, message = evaluate(repository, repo_id, number, reader, operators, snapshot)
        assert_trusted_main(prefix, reader)
        if pull_snapshot(api(f"{prefix}/pulls/{number}", reader), repo_id, number) != snapshot:
            raise ValueError("pull request changed during evaluation")
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError):
        passed, message = False, "Integrity evaluation could not establish a stable trusted result."
    api(f"{prefix}/check-runs/{int(check['id'])}", publisher, method="PATCH", body={
        "status": "completed", "conclusion": "success" if passed else "failure",
        "output": {"title": check_name, "summary": message},
    })
    if passed and message == NO_PROTECTED_CHANGES:
        # GitHub can regenerate the test merge before a merge completes and then
        # reads the head. Only this result is independent of reviews and sign-offs.
        record_on_head(repository, repo_id, number, publisher, snapshot, "success", message)
    elif passed and window:
        try:
            merge_window(repository, repo_id, number, reader, publisher, operators, snapshot, window)
        except Exception as error:
            print("Protected window monitor or retirement failed:", type(error).__name__, file=sys.stderr)
            api(f"{prefix}/check-runs/{int(check['id'])}", publisher, method="PATCH", body={
                "status": "completed", "conclusion": "failure",
                "output": {"title": check_name, "summary": "Protected merge authority could not be confirmed."},
            })
            raise
    print(message)
    return int(not passed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (HTTPError, URLError, OSError, ValueError, KeyError, subprocess.CalledProcessError):
        # API responses and subprocess exceptions may contain request details.
        sys.exit("Unable to publish a trusted integrity result. Check workflow configuration.")
