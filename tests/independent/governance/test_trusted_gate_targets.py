"""Trusted gate routing, repository identity, and exact owner sign-off fixtures."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "governance"))
import github_gate as gate
from integrity import APPROVAL_PREFIX, approval_scope, authorised, protected

REPO = "Confluxor/confluxor"
RID = 123
OWNER = 42
BASE = "a" * 40
HEAD = "b" * 40
MERGE = "c" * 40
TRUSTED = "d" * 40


def pull(target="dev"):
    return dict(id=111, number=7, state="open", mergeable=True, merge_commit_sha=MERGE,
                base=dict(ref=target, sha=BASE, repo=dict(id=RID)),
                head=dict(sha=HEAD), user=dict(id=OWNER))


def upstream():
    return dict(action="completed", workflow_run=dict(event="pull_request",
                path=".github/workflows/offline-regression.yml", repository=dict(id=RID),
                head_sha=HEAD, pull_requests=[pull()]))


class RoutingTests(unittest.TestCase):
    def test_targets_have_distinct_contexts(self):
        self.assertNotEqual(gate.TARGET_CHECKS["main"], gate.TARGET_CHECKS["dev"])
        for target in ("main", "dev"):
            self.assertEqual(gate.pull_snapshot(pull(target), RID, 7),
                             (111, target, BASE, HEAD, MERGE, OWNER))

    def test_snapshot_denies_wrong_target_repository_number_state_and_merge(self):
        for update in (dict(base=dict(ref="feature", repo=dict(id=RID), sha=BASE)),
                       dict(base=dict(ref="dev", repo=dict(id=999), sha=BASE)),
                       dict(number=8), dict(state="closed"), dict(mergeable=False),
                       dict(merge_commit_sha="not-a-sha")):
            with self.subTest(update=update), self.assertRaises(ValueError):
                gate.pull_snapshot(dict(pull(), **update), RID, 7)

    def test_manual_dispatch_binds_number(self):
        self.assertEqual(gate.trigger_pull_request(dict(inputs=dict(pull_request="7")),
                                                "workflow_dispatch", RID), (7, None))

    def test_target_event_only_main(self):
        for target in ("main", "dev"):
            event = dict(number=7, pull_request=pull(target))
            if target == "main":
                self.assertEqual(gate.trigger_pull_request(event, "pull_request_target", RID), (7, None))
            else:
                with self.assertRaises(ValueError):
                    gate.trigger_pull_request(event, "pull_request_target", RID)

    def test_completed_offline_dev_run_is_bound_to_exact_snapshot(self):
        number, expected = gate.trigger_pull_request(upstream(), "workflow_run", RID)
        self.assertEqual(number, 7)
        self.assertEqual(expected, gate.pull_snapshot(pull(), RID, 7)[:4])
        self.assertNotEqual(expected, gate.pull_snapshot(dict(pull(), head=dict(sha=TRUSTED)), RID, 7)[:4])

    def test_completed_offline_main_run_also_routes(self):
        event = upstream()
        event["workflow_run"]["pull_requests"] = [pull("main")]
        self.assertEqual(gate.trigger_pull_request(event, "workflow_run", RID),
                         (7, (111, "main", BASE, HEAD)))

    def test_ambiguous_unrelated_and_forged_upstream_runs_fail_closed(self):
        for update in (dict(event="push"), dict(path="evil.yml"), dict(repository=dict(id=555)),
                       dict(pull_requests=[]), dict(pull_requests=[pull(), pull()]),
                       dict(pull_requests=[pull("feature")]), dict(head_sha=TRUSTED)):
            event = upstream()
            event["workflow_run"].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                gate.trigger_pull_request(event, "workflow_run", RID)
        with self.assertRaises(ValueError):
            gate.trigger_pull_request(dict(upstream(), action="requested"), "workflow_run", RID)

    def test_main_advancement_refuses(self):
        with patch.dict(os.environ, {"GITHUB_SHA": TRUSTED}), patch.object(
                gate, "api", return_value={"object": {"sha": TRUSTED}}) as api:
            gate.assert_trusted_main("/repos/" + REPO, "reader")
            api.return_value = {"object": {"sha": HEAD}}
            with self.assertRaises(ValueError):
                gate.assert_trusted_main("/repos/" + REPO, "reader")

    def test_dev_evaluation_fetches_trusted_main_and_exact_dev_merge(self):
        with patch.dict(os.environ, {"GITHUB_SHA": TRUSTED}), patch.object(
                gate, "assert_trusted_main"), patch.object(
                gate, "get_objects", return_value=(TRUSTED, BASE, HEAD, MERGE)) as fetch, patch.object(
                gate, "protected_merge_changes", return_value=[]) as delta:
            self.assertTrue(gate.evaluate(REPO, RID, 7, "reader", {OWNER},
                                         gate.pull_snapshot(pull(), RID, 7))[0])
            self.assertEqual(fetch.call_args.args[:4], (REPO, 7, "dev", "reader"))
            self.assertEqual(delta.call_args.args[1:], (BASE, HEAD, MERGE))
            fetch.return_value = (HEAD, BASE, HEAD, MERGE)
            with self.assertRaises(ValueError):
                gate.evaluate(REPO, RID, 7, "reader", {OWNER}, gate.pull_snapshot(pull(), RID, 7))

    def test_exact_review_cannot_be_replayed_across_targets(self):
        scope = dict(approval_scope(RID, 7, 111, BASE, HEAD, []), target_ref="dev")
        review = dict(id=1, user=dict(id=99, type="User"), state="APPROVED", commit_id=HEAD,
                      body=APPROVAL_PREFIX + json.dumps(dict(scope, reason="Checked exact changes")))
        self.assertTrue(authorised(scope, [review], {99}, OWNER))
        self.assertFalse(authorised(dict(scope, target_ref="main"), [review], {99}, OWNER))
        self.assertFalse(authorised(scope, [review], {99}, 99))

    def test_hosted_runner_inputs_are_protected(self):
        for name in ("scripts/ci-registered-host.py", "scripts/v1_reference_extensions.py",
                     "scripts/platform/v1-reference-probe.py", "scripts/browser_tools.py",
                     "scripts/distribution/prepare-cli-verifier.sh"):
            self.assertTrue(protected(name, None))
            self.assertTrue(protected(name, {"mode": "100644", "blob": BASE}))


class TransferredOwnerTests(unittest.TestCase):
    def test_exact_owner_signoff_after_transfer(self):
        scope = dict(approval_scope(RID, 7, 111, BASE, HEAD, []), target_ref="dev")
        with tempfile.TemporaryDirectory() as directory:
            event = Path(directory) / "event"
            summary = Path(directory) / "summary"
            event.write_text(json.dumps({"inputs": {"signoff_reason": "Reviewed exact protected changes",
                                                    "signoff_scope": gate.scope_digest(scope)}}))
            env = dict(ORCHESTRIX_FIRST_VERSION_SIGNOFF="enabled", GITHUB_REF="refs/heads/main",
                       GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REPOSITORY=REPO,
                       GITHUB_REPOSITORY_ID=str(RID), ORCHESTRIX_REPOSITORY_ID=str(RID),
                       ORCHESTRIX_OWNER_ID=str(OWNER), GITHUB_REPOSITORY_OWNER_ID="999",
                       GITHUB_ACTOR_ID=str(OWNER), GITHUB_ACTOR="owner",
                       GITHUB_TRIGGERING_ACTOR="owner", GITHUB_RUN_ATTEMPT="1",
                       GITHUB_EVENT_PATH=str(event), GITHUB_STEP_SUMMARY=str(summary))
            with patch.dict(os.environ, env, clear=True), patch.object(gate, "pages", return_value=[]) as releases:
                def allowed(candidate=scope):
                    return gate.owner_signoff(REPO, {OWNER}, OWNER, candidate, "reader")

                self.assertTrue(allowed())
                for key, value in dict(ORCHESTRIX_OWNER_ID="999", GITHUB_ACTOR_ID="999",
                                       GITHUB_REF="refs/heads/dev", GITHUB_RUN_ATTEMPT="2",
                                       GITHUB_TRIGGERING_ACTOR="other", GITHUB_EVENT_NAME="workflow_run",
                                       ORCHESTRIX_FIRST_VERSION_SIGNOFF="", ORCHESTRIX_REPOSITORY_ID="456",
                                       GITHUB_REPOSITORY="Other/repo").items():
                    with self.subTest(key=key), patch.dict(os.environ, {key: value}):
                        self.assertFalse(allowed())
                self.assertFalse(allowed(dict(scope, target_ref="main")))
                self.assertFalse(allowed(dict(scope, head=TRUSTED)))
                self.assertFalse(allowed(dict(scope, repository_id=456)))
                self.assertFalse(gate.owner_signoff(REPO, {OWNER, 55}, OWNER, scope, "reader"))
                self.assertFalse(gate.owner_signoff(REPO, {55}, 55, scope, "reader"))
                releases.return_value = [dict(draft=False, prerelease=False)]
                self.assertFalse(allowed())


class AdminSignoffTests(unittest.TestCase):
    def test_administrator_exact_self_signoff_and_denials(self):
        scope = dict(approval_scope(RID, 7, 111, BASE, HEAD, []), target_ref="main")
        with tempfile.TemporaryDirectory() as directory:
            event = Path(directory) / "event"
            summary = Path(directory) / "summary"
            inputs = {"signoff_reason": "Exact protected changes checked", "signoff_scope": gate.scope_digest(scope)}
            event.write_text(json.dumps({"inputs": inputs}))
            env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/main",
                       GITHUB_REPOSITORY=REPO, GITHUB_REPOSITORY_ID=str(RID),
                       ORCHESTRIX_REPOSITORY_ID=str(RID), GITHUB_ACTOR_ID=str(OWNER),
                       GITHUB_ACTOR="admin", GITHUB_TRIGGERING_ACTOR="admin",
                       GITHUB_RUN_ATTEMPT="1", GITHUB_EVENT_PATH=str(event),
                       GITHUB_STEP_SUMMARY=str(summary))
            with patch.dict(os.environ, env, clear=True), patch.object(gate, "api") as api:
                def allowed(candidate=scope):
                    return gate.admin_signoff(REPO, OWNER, candidate, "reader")

                admin = {"permission": "admin", "user": {"id": OWNER, "type": "User"}}
                api.return_value = admin
                self.assertTrue(allowed())
                api.assert_called_with("/repos/" + REPO + "/collaborators/admin/permission", "reader")
                for permission in ("write", "read", "none"):
                    api.return_value = dict(admin, permission=permission)
                    self.assertFalse(allowed())
                api.return_value = dict(admin, user={"id": 55, "type": "User"})
                self.assertFalse(allowed())
                api.return_value = dict(admin, user={"id": OWNER, "type": "Bot"})
                self.assertFalse(allowed())
                api.return_value = admin
                for key, value in dict(GITHUB_ACTOR_ID="55", GITHUB_TRIGGERING_ACTOR="other",
                                       GITHUB_RUN_ATTEMPT="2", GITHUB_EVENT_NAME="workflow_run",
                                       GITHUB_REF="refs/heads/dev", ORCHESTRIX_REPOSITORY_ID="456",
                                       GITHUB_REPOSITORY="Other/repo").items():
                    with self.subTest(key=key), patch.dict(os.environ, {key: value}):
                        self.assertFalse(allowed())
                self.assertFalse(allowed(dict(scope, target_ref="dev")))
                self.assertFalse(allowed(dict(scope, head=TRUSTED)))
                event.write_text(json.dumps({"inputs": dict(inputs, signoff_reason=" ")}))
                self.assertFalse(allowed())


class RefreshTests(unittest.TestCase):
    def test_only_exact_publisher_result_suppresses_refresh(self):
        for target in ("main", "dev"):
            snapshot = gate.pull_snapshot(pull(target), RID, 7)
            check = dict(head_sha=MERGE, name=gate.TARGET_CHECKS[target],
                         external_id=f"{RID}:7:{target}:{BASE}:{HEAD}",
                         app=dict(slug="mmeshref-orchestrix-integrity"),
                         status="completed", conclusion="success")
            for changes, expected in [
                    ({}, True), (dict(conclusion="failure"), True),
                    (dict(head_sha=TRUSTED), False), (dict(name="other"), False),
                    (dict(app=dict(slug="other")), False), (dict(external_id="other"), False),
                    (dict(status="in_progress", conclusion=None), False)]:
                with self.subTest(target=target, changes=changes), patch.object(
                        gate, "api", return_value={"check_runs": [dict(check, **changes)]}) as read:
                    self.assertEqual(gate.has_result(REPO, RID, 7, snapshot, "reader"), expected)
                    self.assertIn(f"/commits/{MERGE}/check-runs?", read.call_args_list[0].args[0])

    def test_refresh_uses_live_merge_and_full_evaluation(self):
        current = pull()
        snapshot = gate.pull_snapshot(current, RID, 7)
        env = dict(GITHUB_SHA=TRUSTED, GITHUB_RUN_ID="22", GITHUB_EVENT_NAME="schedule")
        for changed in (False, True):
            latest = dict(current, merge_commit_sha=BASE) if changed else current
            with patch.dict(os.environ, env), patch.object(gate, "api", side_effect=[
                    {"object": {"sha": TRUSTED}}, {"id": 8},
                    {"object": {"sha": TRUSTED}}, latest, {}]) as calls, patch.object(
                    gate, "evaluate", return_value=(True, "fresh")) as evaluate:
                self.assertEqual(gate.publish(REPO, RID, 7, "reader", "publisher", {OWNER}, snapshot),
                                 int(changed))
                evaluate.assert_called_once_with(REPO, RID, 7, "reader", {OWNER}, snapshot)
                self.assertEqual(calls.call_args_list[1].kwargs["body"]["head_sha"], MERGE)
                self.assertEqual(calls.call_args.kwargs["body"]["conclusion"],
                                 "failure" if changed else "success")


    def test_schedule_discovery_read_only_and_retry_after_regeneration(self):
        env = dict(GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/main", GITHUB_SHA=TRUSTED,
                   GITHUB_REPOSITORY_ID=str(RID), GITHUB_EVENT_NAME="schedule", READER_TOKEN="reader")
        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / "output"
            env["GITHUB_OUTPUT"] = str(output)
            with patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["gate", "--discover"]), \
                    patch.object(gate, "api", side_effect=[
                        {"object": {"sha": TRUSTED}}, [pull(), pull("unrelated")],
                        pull(), {"check_runs": []}]) as calls:
                self.assertEqual(gate.main(), 0)
                self.assertEqual(output.read_text(), "numbers=[7]\n")
                for call in calls.call_args_list:
                    self.assertEqual(call.args[1], "reader")
                    self.assertNotIn("method", call.kwargs)

    def test_schedule_rechecks_after_concurrency_wait_and_cannot_self_sign(self):
        env = dict(GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/main", GITHUB_SHA=TRUSTED,
                   GITHUB_REPOSITORY_ID=str(RID), GITHUB_EVENT_NAME="schedule", READER_TOKEN="reader",
                   ORCHESTRIX_REPOSITORY_ID=str(RID), ORCHESTRIX_OPERATOR_IDS=str(OWNER),
                   PUBLISHER_TOKEN="publisher", REFRESH_PR="7")
        with patch.dict(os.environ, env, clear=True), patch.object(gate, "api", return_value=pull()), \
                patch.object(gate, "published_runs", return_value=[]), patch.object(gate, "has_result", side_effect=[True, False]), \
                patch.object(gate, "publish", return_value=0) as publish:
            self.assertEqual(gate.main(), 0)
            publish.assert_not_called()
            self.assertEqual(gate.main(), 0)
            self.assertEqual(publish.call_args.args[-1], gate.pull_snapshot(pull(), RID, 7))
            self.assertFalse(gate.admin_signoff(REPO, OWNER, {}, "reader"))
            self.assertFalse(gate.owner_signoff(REPO, {OWNER}, OWNER, {}, "reader"))


    def test_release_completeness_inventory_on_current_tree(self):
        import release_completeness as completeness
        repo = Path(__file__).resolve().parents[3]
        revision = gate.git(repo, "rev-parse", "HEAD").decode().strip()
        plan = completeness.candidate_plan(repo, revision)
        sources = plan["sources"]
        self.assertEqual(plan["suites"]["v11-authenticated-acceptance-guard"], 16)
        self.assertEqual(set(plan["withdrawn"]), {"v04-qualified-runtime-probe", "v04-paired-runtime",
                         "v04-1-scheduling-growth", "target-platform-matrix", "docker-containment",
                         "operational-benchmark"})
        self.assertTrue(set(plan["withdrawn"]).isdisjoint(plan["suites"]))
        self.assertTrue({"v1-telemetry-loopback-tls", "v1-postgresql-scheduling-structure"} <= set(plan["suites"]))
        self.assertTrue(set(completeness.PRIVATE) <= set(plan["suites"]))
        print(f"Release inventory: {len(plan['suites'])} suites")
        self.assertIn("tests/independent/governance/test_trusted_gate_targets.py::"
                      "RefreshTests.test_release_completeness_inventory_on_current_tree", sources)
        self.assertIn("tests/independent/governance/v11_acceptance_gate.py::"
                      "AcceptanceGateTests.test_rejects_substitute_or_duplicate_signing_authority", sources)
        self.assertTrue(any(path.endswith(".cs") for path in (s.split("::")[0] for s in sources)))
        print(f"Candidate test source inventory: {len(sources)} entries")


    def test_completeness_rejects_partial_or_stale_case_results(self):
        import release_completeness as gate
        case = "tests/sample.py::Sample.test_one"
        plan = dict(commit=HEAD, tree=BASE, suites={"sample": 1}, sources=[case])
        catalog = {"sample": {case: [case]}}
        report = dict(suite="sample", commit=HEAD, tree=BASE, runId=12, attempt=1,
                      evidenceSha256=BASE[:1]*64, discoverySha256=gate.fingerprint(catalog["sample"]), status="completed",
                      exitCode=0, results={case: "passed"})

        def validate(**updates):
            return gate.reconcile(plan, catalog, {"sample": dict(report, **updates)}, 12, 1)

        self.assertEqual(validate(), 1)
        for key, value in (("commit", BASE), ("tree", HEAD), ("runId", 13), ("attempt", 2),
                           ("status", "cancelled"), ("exitCode", 1), ("exitCode", False),
                           ("discoverySha256", "0" * 64), ("results", {}),
                           ("results", {"unrelated": "passed"})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(**{key: value})
        for status in ("failed", "cancelled", "skipped", "not-run", "pending", None):
            with self.subTest(status=status), self.assertRaises(ValueError):
                validate(results={case: status})
        plan["sources"].append("tests/sample.py::Sample.test_missing")
        with self.assertRaisesRegex(ValueError, "unaccounted"):
            validate()
        with self.assertRaises(ValueError):
            gate.reconcile(plan, {}, {}, 12, 1)



class MergeWindowTests(unittest.TestCase):
    def setUp(self):
        # Windows test hosts do not expose the trusted Linux runner's timers.
        if not hasattr(gate.signal, "setitimer"):
            self.enterContext(patch.object(gate, "signal"))
        self.current = pull()
        self.snapshot = gate.pull_snapshot(self.current, RID, 7)
        self.scope = dict(approval_scope(RID, 7, 111, BASE, HEAD, []), target_ref="dev")
        self.window = dict(scope=self.scope, authority="operator")
        self.review = dict(id=12, user=dict(id=99, type="User"), state="APPROVED", commit_id=HEAD,
                           body=APPROVAL_PREFIX + json.dumps(dict(self.scope, reason="Verified exact scope")))
        self.writes = []
        self.clock = 0

    def monitor(self, change):
        def sleep(seconds):
            self.clock += seconds
            change()

        def pages(path, *args, **kwargs):
            return [self.review] if path.endswith("reviews") else [self.current]

        def write(*args):
            self.writes.append(args[-2])

        with patch.object(gate, "api", side_effect=lambda *_: self.current), \
                patch.object(gate, "assert_trusted_main"), patch.object(gate, "pages", pages), \
                patch.object(gate, "record_on_head", write), patch.object(gate.time, "sleep", sleep), \
                patch.object(gate.time, "monotonic", lambda: self.clock):
            gate.merge_window(REPO, RID, 7, "r", "p", {99}, self.snapshot, self.window)

    def test_regeneration_rechecks_objects_and_expires(self):
        def evaluate(*args, window):
            self.assertEqual(args[-1][4], TRUSTED)
            window.update(self.window)
            return True, "approved"

        with patch.object(gate, "evaluate", side_effect=evaluate) as checked:
            self.monitor(lambda: self.current.update(merge_commit_sha=TRUSTED))
            checked.assert_called_once()
        self.assertEqual(self.writes, ["success", "failure"])
        self.assertEqual(self.clock, gate.MERGE_WINDOW_SECONDS)

    def test_dismissed_or_withdrawn_before_and_during_window(self):
        for state in ("DISMISSED", "CHANGES_REQUESTED"):
            self.review.update(state="APPROVED")
            self.writes.clear()
            with self.assertRaises(ValueError):
                self.monitor(lambda: self.review.update(state=state))
            self.assertEqual(self.writes, ["success", "failure"])
            self.writes.clear()
            with self.assertRaises(ValueError):
                self.monitor(lambda: None)
            self.assertEqual(self.writes, [])

    def test_regenerated_merge_with_lost_approval_or_changed_scope(self):
        for passed in (True, False):
            self.current = pull()
            self.writes.clear()
            with patch.object(gate, "evaluate", return_value=(passed, "different")), self.assertRaises(ValueError):
                self.monitor(lambda: self.current.update(merge_commit_sha=TRUSTED))
            self.assertEqual(self.writes, ["success", "failure"])

    def test_base_head_target_and_identity_changes_end_window(self):
        for change in (dict(base=dict(pull()["base"], sha=TRUSTED)), dict(head=dict(sha=TRUSTED)),
                       dict(base=pull("main")["base"]), dict(id=112), dict(user=dict(id=97))):
            self.current = pull()
            self.writes.clear()
            with self.assertRaises(ValueError):
                self.monitor(lambda: self.current.update(change))
            self.assertEqual(self.writes, ["success", "failure"])

    def test_manual_publish_and_lost_response(self):
        env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1",
                   GITHUB_SHA=TRUSTED, GITHUB_RUN_ID="22")
        for fault in (False, True):
            checks = []
            def api(path, token, *, method="GET", body=None):
                if method == "GET":
                    return self.current if path.endswith("/pulls/7") else {"object": {"sha": TRUSTED}}
                checks.append(body)
                if fault and body.get("head_sha") == HEAD and body["conclusion"] == "success":
                    raise gate.URLError("lost response")
                return {"id": 8}

            def evaluate(*args, window):
                window.update(self.window)
                return True, "approved"

            with patch.dict(os.environ, env), patch.object(gate, "api", api), \
                    patch.object(gate, "evaluate", evaluate), \
                    patch.object(gate, "live_window", side_effect=[self.snapshot, None]), \
                    patch.object(gate.time, "sleep"):
                args = (REPO, RID, 7, "r", "p", {99}, self.snapshot)
                if fault:
                    with self.assertRaises(gate.URLError):
                        gate.publish(*args)
                    self.assertEqual(checks[-1]["conclusion"], "failure")
                else:
                    self.assertEqual(gate.publish(*args), 0)
            self.assertEqual([item["conclusion"] for item in checks if item.get("head_sha") == HEAD],
                             ["success", "failure"])
            self.assertTrue(all(item["external_id"] == gate.check_id(RID, 7, self.snapshot)
                                for item in checks if "head_sha" in item))

    def test_merge_transition_retires_pass_before_confirmation(self):
        def transition():
            self.current.update(mergeable=None, merge_commit_sha=None)

        def confirmed(*args):
            self.assertEqual(self.writes, ["success", "failure"])
            return True

        with patch.object(gate, "merged_after_transition", side_effect=confirmed, create=True) as check:
            self.monitor(transition)
            check.assert_called_once()
        self.assertEqual(self.writes, ["success", "failure"])
        self.current = pull()
        self.writes.clear()
        with patch.object(gate, "merged_after_transition", return_value=False, create=True), self.assertRaises(ValueError):
            self.monitor(transition)
        self.assertEqual(self.writes, ["success", "failure"])

    def test_transition_confirmation_is_bound_to_the_merged_pr(self):
        merged = dict(pull(), state="closed", merged=True)
        for changes, expected in [({}, True), ({"merged": False}, False), ({"state": "open"}, False),
                                  ({"id": 112}, False), ({"head": {"sha": BASE}}, False),
                                  ({"base": pull("main")["base"]}, False)]:
            commit = dict(sha=MERGE, parents=[dict(sha=BASE), dict(sha=HEAD)], tree=dict(sha=TRUSTED))

            def response(path, token):
                return dict(merged, **changes) if path.endswith("pulls/7") else commit

            with patch.object(gate, "api", response), patch.object(gate.time, "sleep"):
                self.assertIs(gate.merged_after_transition(REPO, RID, 7, "r", self.snapshot), expected)

    def test_retired_window_requires_the_exact_parents_and_tested_tree(self):
        final = "e" * 40
        verified = dict(sha=MERGE, tree=dict(sha=TRUSTED))
        merged = dict(pull(), state="closed", merged=True, merge_commit_sha=final)
        for parents, tree, valid in [([BASE, HEAD], TRUSTED, True), ([HEAD, BASE], TRUSTED, False),
                                     ([BASE, HEAD], HEAD, False), ([BASE], TRUSTED, False)]:
            actual = dict(sha=final, parents=[dict(sha=x) for x in parents], tree=dict(sha=tree))
            with patch.object(gate, "api", side_effect=[pull(), merged, actual, verified]), patch.object(gate.time, "sleep"):
                self.assertIs(gate.merged_after_transition(REPO, RID, 7, "r", self.snapshot), valid)

    def test_advanced_base_retires_pass_then_checks_actual_merge(self):
        for confirmed in (True, False):
            self.current = pull()
            self.writes.clear()
            with patch.object(gate, "merged_after_transition", return_value=confirmed) as recheck:
                def advance():
                    self.current["base"]["sha"] = TRUSTED
                if confirmed:
                    self.monitor(advance)
                else:
                    with self.assertRaises(ValueError):
                        self.monitor(advance)
                recheck.assert_called_once()
                self.assertEqual(self.writes, ["success", "failure"])

    def test_reader_failure_closes_window(self):
        with self.assertRaises(gate.URLError):
            self.monitor(lambda: (_ for _ in ()).throw(gate.URLError("offline")))
        self.assertEqual(self.writes, ["success", "failure"])


class HeadResultTests(unittest.TestCase):
    """Scheduled jobs never open a protected merge window."""
    CLEAN = (True, "No protected paths changed.")

    def run_gate(self, evaluation, *, latest=None, head_runs=(), current=None):
        """Run main() for one PR and return its exit code and its check writes in order."""
        current = current or pull()
        env = dict(GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/main", GITHUB_SHA=TRUSTED,
                   GITHUB_REPOSITORY_ID=str(RID), GITHUB_EVENT_NAME="schedule", GITHUB_RUN_ID="22",
                   ORCHESTRIX_REPOSITORY_ID=str(RID), ORCHESTRIX_OPERATOR_IDS=str(OWNER),
                   READER_TOKEN="reader", PUBLISHER_TOKEN="publisher", REFRESH_PR="7")
        writes, reads = [], []

        def api(path, token, *, method="GET", body=None):
            if method != "GET":
                self.assertEqual(token, "publisher")
                writes.append((method, path, body))
                return {"id": 8}
            self.assertEqual(token, "reader")
            if path.endswith("/git/ref/heads/main"):
                return {"object": {"sha": TRUSTED}}
            if "/check-runs?" in path:
                return {"check_runs": list(head_runs) if f"/commits/{HEAD}/" in path else []}
            reads.append(path)
            return current if len(reads) == 1 else (latest or current)

        def evaluate(*_):
            if isinstance(evaluation, BaseException):
                raise evaluation
            return evaluation

        with patch.dict(os.environ, env, clear=True), patch.object(gate, "api", api), \
                patch.object(gate, "evaluate", evaluate):
            try:
                code = gate.main()
            except Exception as error:
                code = error
        return code, writes

    @staticmethod
    def on_head(writes):
        return [body for method, _, body in writes if method == "POST" and body["head_sha"] == HEAD]

    @staticmethod
    def earlier(**changes):
        return dict(dict(head_sha=HEAD, name=gate.TARGET_CHECKS["dev"], status="completed",
                         conclusion="success", app=dict(slug="mmeshref-orchestrix-integrity")), **changes)

    def test_unprotected_pass_is_recorded_on_merge_then_head(self):
        for target in ("main", "dev"):
            with self.subTest(target=target):
                code, writes = self.run_gate(self.CLEAN, current=pull(target))
                self.assertEqual(code, 0)
                self.assertEqual([method for method, _, _ in writes], ["POST", "PATCH", "POST"])
                self.assertEqual((writes[0][2]["head_sha"], writes[0][2]["status"]), (MERGE, "in_progress"))
                self.assertEqual(writes[1][2]["conclusion"], "success")
                head = writes[2][2]
                self.assertEqual((head["head_sha"], head["status"], head["conclusion"], head["name"]),
                                 (HEAD, "completed", "success", gate.TARGET_CHECKS[target]))
                self.assertEqual(head["external_id"], f"{RID}:7:{target}:{BASE}:{HEAD}")

    def test_scheduled_approved_protected_change_never_reaches_head(self):
        for message in ("Exact protected changes approved by an authorised operator.",
                        "Exact protected changes signed off by their verified repository administrator author.",
                        "Exact protected changes signed off by the repository owner for the first version."):
            with self.subTest(message=message):
                code, writes = self.run_gate((True, message))
                self.assertEqual(code, 0)
                self.assertEqual(writes[-1][2]["conclusion"], "success")
                self.assertEqual(self.on_head(writes), [])

    def test_refused_or_withdrawn_approval_adds_no_head_result(self):
        code, writes = self.run_gate((False, "Protected changes require exact approval."))
        self.assertEqual(code, 1)
        self.assertEqual(writes[-1][2]["conclusion"], "failure")
        self.assertEqual(self.on_head(writes), [])

    def test_changed_head_base_or_merge_during_evaluation_records_no_head_pass(self):
        for latest in (dict(pull(), head=dict(sha=TRUSTED)), dict(pull(), merge_commit_sha=TRUSTED),
                       dict(pull(), base=dict(pull()["base"], sha=TRUSTED)), pull("main")):
            with self.subTest(latest=latest):
                code, writes = self.run_gate(self.CLEAN, latest=latest)
                self.assertEqual(code, 1)
                self.assertEqual(writes[-1][2]["conclusion"], "failure")
                self.assertEqual(self.on_head(writes), [])

    def test_failure_replaces_an_earlier_head_pass(self):
        for evaluation in ((False, "Protected changes require exact approval."), ValueError("unstable")):
            with self.subTest(evaluation=evaluation):
                code, writes = self.run_gate(evaluation, head_runs=[self.earlier()])
                self.assertEqual(code, 1)
                (head,) = self.on_head(writes)
                self.assertEqual((head["name"], head["status"], head["conclusion"]),
                                 (gate.TARGET_CHECKS["dev"], "completed", "failure"))

    def test_unfinished_publication_also_replaces_an_earlier_head_pass(self):
        code, writes = self.run_gate(RuntimeError("interrupted"), head_runs=[self.earlier()])
        self.assertIsInstance(code, RuntimeError)
        self.assertEqual([body["conclusion"] for body in self.on_head(writes)], ["failure"])

    def test_only_this_checks_own_pass_is_replaced(self):
        for changes in (dict(conclusion="failure"), dict(name="other"), dict(app=dict(slug="other")),
                        dict(app=None), dict(head_sha=TRUSTED)):
            with self.subTest(changes=changes):
                _, writes = self.run_gate((False, "refused"), head_runs=[self.earlier(**changes)])
                self.assertEqual(self.on_head(writes), [])

    def test_evaluation_reports_the_unprotected_message_only_without_protected_changes(self):
        env = dict(GITHUB_SHA=TRUSTED, GITHUB_EVENT_NAME="schedule")
        delta = [dict(path="governance/github_gate.py", before=None, after=None)]
        with tempfile.TemporaryDirectory() as directory:
            env["GITHUB_STEP_SUMMARY"] = str(Path(directory) / "summary")
            with patch.dict(os.environ, env, clear=True), patch.object(gate, "assert_trusted_main"), \
                    patch.object(gate, "get_objects", return_value=(TRUSTED, BASE, HEAD, MERGE)), \
                    patch.object(gate, "pages", return_value=[]), \
                    patch.object(gate, "protected_merge_changes", side_effect=[[], delta, delta]), \
                    patch.object(gate, "authorised", side_effect=[True, False]):
                snapshot = gate.pull_snapshot(pull(), RID, 7)
                results = [gate.evaluate(REPO, RID, 7, "reader", {99}, snapshot) for _ in range(3)]
        self.assertEqual(results[0], self.CLEAN)
        self.assertEqual([passed for passed, _ in results], [True, True, False])
        self.assertNotIn(self.CLEAN[1], [message for _, message in results[1:]])


class HeadRecoveryTests(unittest.TestCase):
    """The scheduled refresh repairs a head that disagrees with the completed merge result."""
    CLEAN = (True, "No protected paths changed.")
    APPROVED = (True, "Exact protected changes approved by an authorised operator.")
    REFUSED = (False, "Protected changes require exact approval. See the trusted job summary.")

    def setUp(self):
        self.runs = []       # Check runs held by the fake GitHub, oldest first.
        self.current = pull()
        self.head_fault = None  # None, "rejected" or "response lost", for one head write.
        self.evaluations = 0
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "output"

    def api(self, path, token, *, method="GET", body=None):
        if method == "GET":
            self.assertEqual(token, "reader")
            if path.endswith("/git/ref/heads/main"):
                return {"object": {"sha": TRUSTED}}
            if "/check-runs?" in path:
                commit = path.split("/commits/")[1].split("/")[0]
                return {"check_runs": [run for run in self.runs if run["head_sha"] == commit][-1:]}
            return [self.current] if "/pulls?" in path else self.current
        self.assertEqual(token, "publisher")
        if method == "PATCH":
            self.runs[int(path.rsplit("/", 1)[1]) - 1].update(body)
            return {}
        fault = self.head_fault if body["head_sha"] == HEAD else None
        if fault:
            self.head_fault = None
        if fault != "rejected":
            self.runs.append(dict(dict(conclusion=None), **body, id=len(self.runs) + 1,
                                  app=dict(slug="mmeshref-orchestrix-integrity")))
        if fault:
            raise gate.URLError(fault)
        return {"id": len(self.runs)}

    def gate(self, evaluation, *arguments):
        def evaluate(*_):
            self.evaluations += 1
            return evaluation

        env = dict(GITHUB_REPOSITORY=REPO, GITHUB_REF="refs/heads/main", GITHUB_SHA=TRUSTED,
                   GITHUB_REPOSITORY_ID=str(RID), GITHUB_EVENT_NAME="schedule", GITHUB_RUN_ID="22",
                   ORCHESTRIX_REPOSITORY_ID=str(RID), ORCHESTRIX_OPERATOR_IDS=str(OWNER),
                   READER_TOKEN="reader", PUBLISHER_TOKEN="publisher", REFRESH_PR="7",
                   GITHUB_OUTPUT=str(self.output))
        with patch.dict(os.environ, env, clear=True), patch.object(gate, "api", self.api), \
                patch.object(gate, "evaluate", evaluate), patch.object(sys, "argv", ["gate", *arguments]):
            return gate.main()

    def discovered(self):
        self.output.write_text("")
        self.assertEqual(self.gate(self.REFUSED, "--discover"), 0)
        return json.loads(self.output.read_text().removeprefix("numbers="))

    def conclusions(self, commit):
        return [run["conclusion"] for run in self.runs if run["head_sha"] == commit]

    def settled(self):
        """Nothing is discovered, and a queued refresh neither evaluates nor writes."""
        before = copy.deepcopy(self.runs), self.evaluations
        self.assertEqual(self.discovered(), [])
        self.assertEqual(self.gate(self.CLEAN), 0)
        self.assertEqual((self.runs, self.evaluations), before)

    def test_refresh_recovers_after_the_head_result_was_not_published(self):
        for fault in ("rejected", "response lost"):
            with self.subTest(fault=fault):
                self.runs, self.evaluations, self.head_fault = [], 0, fault
                with self.assertRaises(gate.URLError):
                    self.gate(self.CLEAN)
                self.assertEqual(self.conclusions(MERGE), ["success"])
                self.assertNotEqual(self.conclusions(HEAD)[-1:], ["success"])
                self.assertEqual(self.discovered(), [7])
                self.assertEqual(self.gate(self.CLEAN), 0)
                self.assertEqual(self.evaluations, 2)
                self.assertEqual(self.conclusions(HEAD)[-1], "success")
                self.settled()

    def test_recovery_evaluates_again_and_never_copies_the_earlier_pass(self):
        self.head_fault = "rejected"
        with self.assertRaises(gate.URLError):
            self.gate(self.CLEAN)
        self.assertEqual(self.gate(self.REFUSED), 1)
        self.assertEqual(self.conclusions(MERGE), ["success", "failure"])
        self.assertEqual(self.conclusions(HEAD), [])
        self.settled()

    def test_scheduled_scan_retires_an_orphaned_window(self):
        self.assertEqual(self.gate(self.APPROVED), 0)
        self.runs.append(dict(self.runs[-1], head_sha=HEAD, output=dict(summary=gate.WINDOW_MESSAGE)))
        self.assertEqual(self.discovered(), [7])
        self.assertEqual(self.gate(self.APPROVED), 0)
        self.assertEqual(self.conclusions(HEAD), ["success", "failure"])
        self.settled()

    def test_refresh_retries_a_head_withdrawal_that_was_not_published(self):
        self.assertEqual(self.gate(self.CLEAN), 0)
        self.current = dict(pull(), merge_commit_sha=TRUSTED)
        self.head_fault = "rejected"
        with self.assertRaises(gate.URLError):
            self.gate(self.REFUSED)
        self.assertEqual(self.conclusions(TRUSTED), ["failure"])
        self.assertEqual(self.conclusions(HEAD), ["success"])
        self.assertEqual(self.discovered(), [7])
        self.assertEqual(self.gate(self.REFUSED), 1)
        self.assertEqual(self.conclusions(HEAD), ["success", "failure"])
        self.settled()

    def test_refused_and_approved_results_are_left_alone_without_a_head_result(self):
        for evaluation, code in ((self.REFUSED, 1), (self.APPROVED, 0)):
            with self.subTest(evaluation=evaluation):
                self.runs = []
                self.assertEqual(self.gate(evaluation), code)
                self.settled()
                self.assertEqual(self.conclusions(HEAD), [])

    def test_withdrawn_approval_stays_refused_after_the_merge_is_regenerated(self):
        self.assertEqual(self.gate(self.APPROVED), 0)
        self.current = dict(pull(), merge_commit_sha=TRUSTED)
        self.assertEqual(self.discovered(), [7])
        self.assertEqual(self.gate(self.REFUSED), 1)
        self.assertEqual(self.conclusions(TRUSTED), ["failure"])
        self.assertEqual(self.conclusions(HEAD), [])
        self.settled()


if __name__ == "__main__":
    unittest.main()
