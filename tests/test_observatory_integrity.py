"""Phase 3 regression tests: bounded collection, revision binding, independent gates, status
indicator, public/private boundary. Fixtures and mocks only; no network.

Each control has a discriminating (negative) fixture; docs/observatory/README.md lists the
mutation that proves each test can fail.
"""
import copy
from datetime import datetime, timedelta
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_observatory_e0 import (Base, CLAIMS, FACTS, NOW, ROOT, SCRATCH, WORKFLOW, O, S, load, model,  # noqa: E402
                                 statuses)

import observatory_boundary as B  # noqa: E402
import observatory_ci as CI  # noqa: E402
import observatory_e0_collect as C  # noqa: E402
import observatory_local_runner as LR  # noqa: E402

REPO = "humanaios-ui/humanaios"
H1, H2 = "a" * 40, "b" * 40


class FakeGitHub:
    """Deterministic stand-in for read-only gh calls. heads: successive answers for the default-branch head."""

    def __init__(self, n_prs=3, threads=None, checks=None, heads=(H1,), fail_checks=False, page=100):
        self.n_prs, self.heads, self.fail_checks = n_prs, list(heads), fail_checks
        self.threads = threads or {}
        self.checks = checks or {}
        self.calls = 0

    def head(self):
        return self.heads.pop(0) if len(self.heads) > 1 else self.heads[0]

    def __call__(self, args):
        self.calls += 1
        a = args[1] if args[0] == "api" else ""
        if a == "graphql":
            return self.graphql(args[-1])
        if a == f"repos/{REPO}":
            return {"default_branch": "main", "visibility": "public"}
        if a.endswith("/commits/main"):
            return {"sha": self.head()}
        if "/check-runs" in a:
            sha = a.split("/commits/")[1].split("/")[0]
            if self.fail_checks:
                raise RuntimeError("SECRET-BODY forbidden")
            return {"total_count": len(self.checks.get(sha, [])), "check_runs": self.checks.get(sha, [])}
        if "/commits/" in a:
            return {"sha": a.rsplit("/", 1)[1], "commit": {"committer": {"date": "2026-12-03T07:33:05Z"}}}
        if "/actions/runs" in a:
            return {"total_count": 0, "workflow_runs": []}
        if "/actions/workflows" in a:
            return {"workflows": []}
        if "/compare/" in a:
            return {"files": [{"filename": "src/x.py"}]}
        raise AssertionError("unexpected call " + a)

    def graphql(self, q):
        m = re.search(r"pullRequests\(states:(\w+)\)\{totalCount\}", q)
        if m:
            return {"data": {"repository": {"pullRequests": {"totalCount": self.n_prs if m.group(1) == "OPEN" else 0}}}}
        field = "issues" if "issues(" in q else "pullRequests"
        merged = "states:MERGED" in q
        total = 0 if merged else (self.n_prs if field == "pullRequests" else 2)
        size = int(re.search(r"first:(\d+)", q).group(1))
        start = int(re.search(r'after:"(\d+)"', q).group(1)) if 'after:"' in q else 0
        end = min(start + size, total)
        if field == "issues":
            nodes = [{"number": i, "labels": {"nodes": []}} for i in range(start, end)]
        else:
            nodes = [{"number": 100 + i, "headRefOid": H1, "isDraft": False, "author": {"__typename": "Bot", "login": "dependabot"},
                      "reviewThreads": {"totalCount": len(self.threads.get(100 + i, [])),
                                        "nodes": self.threads.get(100 + i, [])}} for i in range(start, end)] if not merged else []
        return {"data": {"repository": {field: {"totalCount": total, "pageInfo": {"hasNextPage": end < total, "endCursor": str(end)},
                                                "nodes": nodes}}}}


def collect(fake, caps=None, rev=("c" * 40, False)):
    caps = dict(C.CAPS, **(caps or {}))
    git = lambda cmd: "a.py\nb.py\n"  # noqa: E731
    return C.collect(REPO, CLAIMS, "/nonexistent", gh=C.Gh(fake), git=git, caps=caps,
                     now=lambda: "2026-12-06T22:00:00Z", rev_fn=lambda: rev)


class TestCollection(unittest.TestCase):
    def test_complete_collection_records_four_revisions(self):
        f = collect(FakeGitHub(heads=(H1,)))
        self.assertEqual(f["collection"]["status"], "COMPLETE")
        r = f["revisions"]
        self.assertEqual((r["observed_source_sha"], r["current_head"]), (H1, H1))
        self.assertEqual(r["collector_revision"], "c" * 40)
        self.assertEqual(r["generated_output_revision"], "UNASSIGNED_AT_GENERATION")
        self.assertGreater(f["collection"]["api_requests"], 5)

    def test_pagination_cap_reports_omitted_and_marks_partial(self):
        f = collect(FakeGitHub(n_prs=5), caps={"pages": 2, "page_size": 2})
        cv = f["coverage"]["open_prs"]
        self.assertEqual((cv["total_available"], cv["inspected"], cv["omitted"], cv["complete"]), (5, 4, 1, False))
        self.assertEqual(f["collection"]["status"], "PARTIAL")
        self.assertIn("INCOMPLETE_OPEN_PRS", f["collection"]["reasons"])

    def test_thread_overflow_is_omitted_not_zero(self):
        threads = {100: [{"isResolved": False, "isOutdated": False}] * 2}
        f = collect(FakeGitHub(n_prs=1, threads=threads))
        pr = f["open_prs"][0]
        self.assertEqual((pr["unresolved_threads"], pr["outdated_unresolved_threads"]), (2, 0))
        fake = FakeGitHub(n_prs=1, threads=threads)
        orig = fake.graphql

        def lying(q):  # server reports 5 threads but returns 2 (cap hit)
            out = orig(q)
            for n in out["data"]["repository"].get("pullRequests", {}).get("nodes", []):
                n["reviewThreads"]["totalCount"] = 5
            return out
        fake.graphql = lying
        f = collect(fake)
        cv = f["coverage"]["review_threads"]
        self.assertEqual((cv["total_available"], cv["inspected"], cv["omitted"], cv["complete"]), (5, 2, 3, False))

    def test_unresolved_and_outdated_threads_counted_separately(self):
        t = [{"isResolved": False, "isOutdated": False}, {"isResolved": False, "isOutdated": True},
             {"isResolved": True, "isOutdated": True}]
        pr = collect(FakeGitHub(n_prs=1, threads={100: t}))["open_prs"][0]
        self.assertEqual((pr["unresolved_threads"], pr["outdated_unresolved_threads"], pr["resolved_threads"]), (1, 1, 1))

    def test_check_runs_keep_their_own_head_sha(self):
        own = [{"head_sha": H2, "conclusion": "success"}]  # a check that belongs to another commit
        f = collect(FakeGitHub(checks={H1: own}))
        self.assertEqual(f["observed_head_checks"]["head_sha_mismatch"], 1)
        self.assertEqual(f["pr_checks"][0]["head_sha_mismatch"], 1)

    def test_inaccessible_checks_are_counted_not_dropped(self):
        f = collect(FakeGitHub(n_prs=1, fail_checks=True))
        self.assertEqual(f["coverage"]["observed_head_check_runs"]["inaccessible"], 1)
        self.assertIsNone(f["observed_head_checks"])
        self.assertGreaterEqual(f["coverage"]["pr_check_runs"]["inaccessible"], 1)
        self.assertFalse(f["coverage"]["pr_check_runs"]["complete"])
        self.assertNotIn("SECRET", json.dumps(f))

    def test_head_moved_during_collection_is_partial_and_stale(self):
        f = collect(FakeGitHub(heads=(H1, H2)))
        self.assertEqual(f["collection"]["status"], "PARTIAL")
        self.assertIn("HEAD_MOVED_DURING_COLLECTION", f["collection"]["reasons"])
        self.assertEqual(f["revisions"]["current_head"], H2)
        self.assertEqual(O.compute_freshness(f)["status"], "STALE")

    def test_dirty_collector_is_partial(self):
        f = collect(FakeGitHub(), rev=("c" * 40, True))
        self.assertIn("COLLECTOR_DIRTY", f["collection"]["reasons"])
        self.assertEqual(f["collection"]["status"], "PARTIAL")

    def test_collected_facts_pass_the_allowlist(self):
        f = collect(FakeGitHub(n_prs=2))
        projected, dropped = B.project_facts(f)
        self.assertEqual(dropped, [])
        self.assertEqual(projected, f)


class TestObservationBinding(Base):
    def test_partial_coverage_caps_claims_at_amber(self):
        f = copy.deepcopy(self.facts)
        for p in f["open_prs"]:
            p["unresolved_threads"] = p["outdated_unresolved_threads"] = 0
        self.assertEqual(model(f, self.claims)["by_id"]["review-open"]["status"], "GREEN")
        f["coverage"]["open_prs"].update(complete=False, omitted=3)
        m = model(f, self.claims)
        self.assertEqual(m["by_id"]["review-open"]["status"], "AMBER")
        self.assertIn("PARTIAL", m["by_id"]["review-open"]["summary"])

    def test_unrecorded_coverage_is_unknown_never_complete(self):
        f = copy.deepcopy(self.facts)
        del f["coverage"], f["collection"]
        m = model(f, self.claims)
        self.assertEqual(m["freshness"]["status"], "UNKNOWN")
        for cid in ("review-open", "ci-checks-head"):
            self.assertNotEqual(m["by_id"][cid]["status"], "GREEN")

    def test_check_head_sha_mismatch_is_stale_not_green(self):
        f = copy.deepcopy(self.facts)
        f["observed_head_checks"].update(head_sha_mismatch=1, failed=0)
        c = model(f, self.claims)["by_id"]["ci-checks-head"]
        self.assertEqual(c["status"], "GRAY")
        self.assertTrue(c["stale"])

    def test_failed_check_at_exact_head_is_red(self):
        f = copy.deepcopy(self.facts)
        f["observed_head_checks"].update(head_sha_mismatch=0, failed=2)
        self.assertEqual(model(f, self.claims)["by_id"]["ci-checks-head"]["status"], "RED")

    def test_outdated_unresolved_threads_are_surfaced(self):
        f = copy.deepcopy(self.facts)
        for p in f["open_prs"]:
            p["unresolved_threads"] = p["outdated_unresolved_threads"] = 0
        f["open_prs"][0]["outdated_unresolved_threads"] = 2
        c = model(f, self.claims)["by_id"]["review-open"]
        self.assertEqual(c["status"], "AMBER")
        self.assertIn("2 unresolved outdated", c["summary"])

    def test_ttl_expiry_makes_snapshot_stale(self):
        f = copy.deepcopy(self.facts)
        self.assertEqual(O.compute_freshness(f, NOW)["status"], "FRESH")
        late = "2026-12-08T00:00:00Z"
        fr = O.compute_freshness(f, late)
        self.assertEqual(fr["status"], "STALE")
        self.assertIn("TTL", fr["reason"])

    def test_partial_collection_is_stale_even_when_head_equal(self):
        f = copy.deepcopy(self.facts)
        f["collection"].update(status="PARTIAL", reasons=["INCOMPLETE_OPEN_PRS"])
        self.assertEqual(O.compute_freshness(f)["status"], "STALE")

    def test_source_change_without_new_commit_recomputes_same_sha(self):
        """CI completion, thread resolution and issue close do not change the head SHA."""
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        prior = load(os.path.join(pub, O.MANIFEST_NAME))
        base_key = prior["idempotency_key"]
        cases = {
            "ci_completed": lambda f: f["observed_head_checks"].update(failed=0),
            "review_finding": lambda f: f["open_prs"][0].update(unresolved_threads=3),
            "issue_resolved": lambda f: f["open_issues"].pop(),
        }
        for event, mutate in cases.items():
            f = copy.deepcopy(self.facts)
            mutate(f)
            self.assertEqual(f["observed_sha"], self.facts["observed_sha"])
            r = self.run_pub(self.d("p_" + event), self.d("w_" + event), facts=f)
            self.assertNotEqual(r["idempotency_key"], base_key, event)  # not a duplicate: inputs changed
            self.assertEqual(r["outcome"], "CHANGED", event)

    def test_event_types_recompute_only_their_claims(self):
        m = O.build_model(self.facts, self.claims, load_prior(self), "review_finding")
        rec = {c["id"] for c in m["claims"] if c["decision"] == "RECOMPUTE"}
        self.assertIn("review-open", rec)
        self.assertNotIn("res-api", rec)
        self.assertNotIn("ci-docctl", rec)


def load_prior(case):
    pub, work = case.d("pub"), case.d("work")
    case.run_pub(pub, work)
    return load(os.path.join(pub, O.MANIFEST_NAME))


class TestStatusIndicator(Base):
    def published(self):
        pub = self.d("pub")
        r = self.run_pub(pub, self.d("work"))
        self.assertEqual(r["outcome"], "CHANGED")
        return pub

    def test_success_with_fresh_complete_snapshot_is_current(self):
        pub = self.published()
        st = S.build_status(pub, "OK", "NONE", NOW, observed_at=self.facts["observed_at"])
        self.assertEqual(st["state"], "CURRENT")
        self.assertEqual(st["valid_until"], (datetime.strptime(self.facts["observed_at"], "%Y-%m-%dT%H:%M:%SZ") + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def test_every_non_success_outcome_is_never_current(self):
        pub = self.published()
        for outcome in ("FAILED", "HELD", "CANCELLED", "SKIPPED", "IGNORED", "UNKNOWN", "", "garbage", None):
            st = S.build_status(pub, outcome, "UNKNOWN", NOW)
            self.assertNotEqual(st["state"], "CURRENT", outcome)
            self.assertEqual(st["last_valid_source_sha"], self.facts["observed_sha"])

    def test_unrecognised_outcome_is_unknown_not_stale(self):
        pub = self.published()
        for outcome in ("garbage", "", None):
            st = S.build_status(pub, outcome, "UNKNOWN", NOW)
            self.assertEqual(st["state"], "UNKNOWN", outcome)
            self.assertEqual(st["last_run_outcome"], "UNKNOWN")

    def test_ttl_expiry_is_never_current(self):
        pub = self.published()
        st = S.build_status(pub, "OK", "NONE", "2026-12-09T00:00:00Z")
        self.assertEqual(st["state"], "STALE_TTL_EXPIRED")

    def test_partial_or_stale_snapshot_is_never_current(self):
        f = copy.deepcopy(self.facts)
        f["collection"].update(status="PARTIAL", reasons=["INCOMPLETE_OPEN_PRS"])
        pub = self.d("pub2")
        self.assertEqual(self.run_pub(pub, self.d("w2"), facts=f)["outcome"], "CHANGED")
        st = S.build_status(pub, "OK", "NONE", NOW)
        self.assertNotEqual(st["state"], "CURRENT")

    def test_missing_snapshot_is_unknown(self):
        st = S.build_status(self.d("empty"), "OK", "NONE", NOW)
        self.assertEqual(st["state"], "UNKNOWN")

    def test_job_result_mapping_never_promotes(self):
        for result, expected in (("failure", "FAILED"), ("cancelled", "CANCELLED"), ("skipped", "SKIPPED"),
                                 ("", "UNKNOWN"), ("weird", "UNKNOWN")):
            self.assertEqual(CI.map_outcome(result, "CHANGED")[0], expected)
        self.assertEqual(CI.map_outcome("success", "")[0], "UNKNOWN")  # success without a generator outcome
        self.assertEqual(CI.map_outcome("success", "CHANGED")[0], "OK")
        self.assertEqual(CI.map_outcome("success", "NOOP")[0], "UNCHANGED")
        self.assertEqual(CI.map_outcome("success", "FAILED", "VALIDATION_ERROR"), ("FAILED", "VALIDATION_ERROR"))

    def test_indicator_text_is_not_color_only(self):
        pub = self.published()
        svg = S.render_status_svg(S.build_status(pub, "CANCELLED", "UNKNOWN", NOW))
        self.assertIn("STALE", svg)
        self.assertIn("valid until", svg)
        self.assertIn("polygon", svg)  # shape cue


class TestPipelineIntegrity(Base):
    def test_duplicate_and_concurrent_observations_are_noop(self):
        pub = self.d("pub")
        self.assertEqual(self.run_pub(pub, self.d("w1"))["outcome"], "CHANGED")
        before = open(os.path.join(pub, O.MANIFEST_NAME), "rb").read()
        f2 = copy.deepcopy(self.facts)  # a parallel observation: same inputs, other timings and observation time
        f2["observed_at"] = "2026-12-06T22:41:00Z"
        f2["collection"].update(api_requests=99, collection_seconds=7.5, started_at="x", ended_at="y")
        r = self.run_pub(pub, self.d("w2"), facts=f2)
        self.assertEqual(r["outcome"], "NOOP")
        self.assertEqual(before, open(os.path.join(pub, O.MANIFEST_NAME), "rb").read())

    def test_noop_extends_validity_from_the_new_observation(self):
        pub = self.d("pub")
        self.run_pub(pub, self.d("w1"))
        f2 = copy.deepcopy(self.facts)
        f2["observed_at"] = "2026-12-07T10:00:00Z"
        self.run_pub(pub, self.d("w2"), facts=f2, now="2026-12-07T10:00:05Z")
        st = load(os.path.join(pub, "observatory-status.json"))
        self.assertEqual(st["state"], "CURRENT")
        self.assertEqual(st["valid_until"], "2026-12-08T10:00:00Z")

    def test_generator_exception_text_never_reaches_outputs(self):
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        before = open(os.path.join(pub, O.SVG_NAME), "rb").read()
        orig = O.render_all
        O.render_all = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("SECRET-TOKEN-VALUE reviewer@example.org"))
        self.addCleanup(setattr, O, "render_all", orig)
        f = copy.deepcopy(self.facts)
        f["observed_sha"] = "9" * 40
        f["head_check"]["current_head"] = "9" * 40
        r = self.run_pub(pub, work, facts=f)
        self.assertEqual((r["outcome"], r["failure_class"]), ("FAILED", "GENERATION_ERROR"))
        blob = json.dumps(r) + open(os.path.join(pub, "observatory-status.json")).read() + open(os.path.join(pub, "observatory-status.svg")).read()
        self.assertNotIn("SECRET", blob)
        self.assertNotIn("example.org", blob)
        self.assertEqual(before, open(os.path.join(pub, O.SVG_NAME), "rb").read())
        self.assertNotEqual(load(os.path.join(pub, "observatory-status.json"))["state"], "CURRENT")


class TestLocalRunner(Base):
    def run_case(self, event, variables, job_result=None):
        pub = self.d("pub")
        self.run_pub(pub, self.d("seed"))
        before = {n: open(os.path.join(pub, n), "rb").read() for n in O.SNAPSHOT_FILES}
        out = self.d("run_" + event + "_" + "_".join(sorted(variables)) + str(job_result))
        res = LR.simulate(os.path.join(SCRATCH, "facts.json"), os.path.join(SCRATCH, "claims.json"), pub, out,
                          {"EVENT_NAME": event}, variables, NOW, job_result)
        after = {n: open(os.path.join(pub, n), "rb").read() for n in O.SNAPSHOT_FILES}
        self.assertEqual(before, after, "dry-run must never touch the snapshot")
        self.assertFalse(res["published"])
        return res

    def test_gates_closed_means_skipped_never_current(self):
        for event in ("workflow_dispatch", "push"):
            res = self.run_case(event, {})
            self.assertEqual((res["refresh_result"], res["mapped_outcome"]), ("skipped", "SKIPPED"))
            self.assertNotEqual(res["status_state"], "CURRENT")

    def test_each_gate_opens_only_its_own_trigger(self):
        self.assertEqual(self.run_case("workflow_dispatch", {"OBSERVATORY_EVENTS_ENABLED": "true"})["refresh_result"], "skipped")
        self.assertEqual(self.run_case("push", {"OBSERVATORY_DRYRUN_ENABLED": "true"})["refresh_result"], "skipped")
        self.assertEqual(self.run_case("workflow_dispatch", {"OBSERVATORY_DRYRUN_ENABLED": "true"})["refresh_result"], "success")
        self.assertEqual(self.run_case("push", {"OBSERVATORY_EVENTS_ENABLED": "true"})["refresh_result"], "success")
        self.assertEqual(self.run_case("push", {"OBSERVATORY_PUBLISH_ENABLED": "true"})["refresh_result"], "skipped")

    def test_injected_failure_cancel_skip_never_current(self):
        v = {"OBSERVATORY_DRYRUN_ENABLED": "true"}
        for jr, exp in (("failure", "FAILED"), ("cancelled", "CANCELLED"), ("skipped", "SKIPPED")):
            res = self.run_case("workflow_dispatch", v, jr)
            self.assertEqual(res["mapped_outcome"], exp)
            self.assertNotEqual(res["status_state"], "CURRENT")

    def test_malformed_event_is_held(self):
        pub = self.d("pub")
        self.write_inputs()
        r = O.run_update(os.path.join(SCRATCH, "facts.json"), os.path.join(SCRATCH, "claims.json"), pub, self.d("w"),
                         {"event_name": ["x"]}, NOW, "dry-run", 0)
        self.assertEqual((r["outcome"], r["failure_class"]), ("HELD", "MALFORMED_EVENT"))


def evaluate_if(expr, event, variables, actor="octocat", message=""):
    """Evaluate a workflow `if:` expression with a tiny translator (the YAML under test is repo-local)."""
    e = " ".join(expr.split())
    e = re.sub(r"vars\.(\w+)", r'V.get("\1")', e)
    e = e.replace("github.event_name", "EV").replace("github.actor", "ACTOR").replace("github.event.head_commit.message", "MSG")
    e = e.replace("always()", "True").replace("&&", " and ").replace("||", " or ")
    e = re.sub(r"!(?!=)", " not ", e)
    return bool(eval(e, {"__builtins__": {}}, {"V": variables, "EV": event, "ACTOR": actor, "MSG": message,  # noqa: S307
                                                "contains": lambda a, b: b in a}))


class TestWorkflowGates(unittest.TestCase):
    def setUp(self):
        import yaml
        self.doc = yaml.safe_load(open(WORKFLOW, encoding="utf-8"))
        self.events = ["workflow_dispatch", "push", "pull_request", "workflow_run", "issues", "pull_request_review", "schedule"]
        self.gates = ("OBSERVATORY_DRYRUN_ENABLED", "OBSERVATORY_EVENTS_ENABLED", "OBSERVATORY_PUBLISH_ENABLED")

    def combos(self):
        for mask in range(8):
            yield {g: "true" for i, g in enumerate(self.gates) if mask >> i & 1}

    def test_three_gates_are_independent(self):
        for name, job in self.doc["jobs"].items():
            for v in self.combos():
                for ev in self.events:
                    want = v.get("OBSERVATORY_DRYRUN_ENABLED") == "true" if ev == "workflow_dispatch" else v.get("OBSERVATORY_EVENTS_ENABLED") == "true"
                    self.assertEqual(evaluate_if(job["if"], ev, v), want, (name, ev, v))
                    self.assertEqual(LR.gate_open(ev, v), want)

    def test_all_unset_runs_nothing_and_publish_alone_runs_nothing(self):
        for job in self.doc["jobs"].values():
            for ev in self.events:
                self.assertFalse(evaluate_if(job["if"], ev, {}))
                self.assertFalse(evaluate_if(job["if"], ev, {"OBSERVATORY_PUBLISH_ENABLED": "true"}))

    def test_bot_actor_and_skip_marker_never_run(self):
        job = self.doc["jobs"]["refresh"]
        on = {"OBSERVATORY_EVENTS_ENABLED": "true"}
        self.assertFalse(evaluate_if(job["if"], "push", on, actor="github-actions[bot]"))
        self.assertFalse(evaluate_if(job["if"], "push", on, message="x [skip ci]"))
        self.assertTrue(evaluate_if(job["if"], "push", on))

    def test_no_publish_capability_in_active_yaml(self):
        text = json.dumps(self.doc)
        for bad in ("contents\": \"write", "OBSERVATORY_PUBLISH", "--mode publish", "secrets."):
            self.assertNotIn(bad, text)
        for job in self.doc["jobs"].values():
            self.assertNotIn("environment", job)

    def test_untrusted_code_never_runs_with_privileges(self):
        self.assertNotIn("pull_request_target", self.doc[True])
        for job in self.doc["jobs"].values():
            for step in job["steps"]:
                if str(step.get("uses", "")).startswith("actions/checkout"):
                    ref = step["with"]["ref"]
                    self.assertNotIn("head", ref.replace("head_commit", ""))
                    self.assertIn("default_branch", ref)
                    self.assertIs(step["with"]["persist-credentials"], False)

    def test_artifacts_exclude_raw_facts(self):
        for job in self.doc["jobs"].values():
            for step in job["steps"]:
                if str(step.get("uses", "")).startswith("actions/upload-artifact"):
                    self.assertNotIn("facts.json", step["with"]["path"])
                    self.assertNotIn("event.json", step["with"]["path"])

    def test_permissions_are_read_only(self):
        self.assertEqual(self.doc["permissions"], {"contents": "read"})
        for job in self.doc["jobs"].values():
            for scope, level in (job.get("permissions") or {}).items():
                self.assertEqual(level, "read", scope)


class TestBoundary(Base):
    def test_allowlist_drops_unknown_fields_by_path_only(self):
        f = copy.deepcopy(self.facts)
        f["open_prs"][0]["review_body"] = "please contact someone@example.org"
        f["reviewers"] = ["alice"]
        projected, dropped = B.project_facts(f)
        self.assertEqual(dropped, ["open_prs[].review_body", "reviewers"])
        self.assertNotIn("example.org", json.dumps(projected))

    def test_extra_field_in_facts_fails_closed_without_echo(self):
        pub = self.d("pub")
        self.run_pub(pub, self.d("w1"))
        before = open(os.path.join(pub, O.MANIFEST_NAME), "rb").read()
        f = copy.deepcopy(self.facts)
        f["open_prs"][0]["review_body"] = "SECRET-COMMENT"
        f["observed_sha"] = f["head_check"]["current_head"] = "8" * 40
        r = self.run_pub(pub, self.d("w2"), facts=f)
        self.assertEqual((r["outcome"], r["failure_class"]), ("FAILED", "BOUNDARY_ERROR"))
        self.assertNotIn("SECRET", json.dumps(r))
        self.assertEqual(before, open(os.path.join(pub, O.MANIFEST_NAME), "rb").read())

    def test_scan_detects_restricted_content(self):
        for text, code in (("mail a.b@corp.example", "EMAIL"), ("ghp_" + "A" * 30, "TOKEN"),
                           ("AKIA" + "A" * 16, "TOKEN"), ("-----BEGIN RSA PRIVATE KEY-----", "TOKEN"),
                           ("password=hunter2hunter2", "CREDENTIAL_ASSIGNMENT"), ("see /root/work/x", "LOCAL_PATH"),
                           ("https://evil.example/x", "URL_NOT_ALLOWLISTED"), ("humanaios-ui/private-repo", "REPO_NOT_ALLOWLISTED"),
                           ("host 10.1.2.3", "INTERNAL_ADDRESS")):
            self.assertIn(code, B.scan_text(text), text)
        self.assertEqual(B.scan_text("humanaios-ui/humanaios and humanaios-ui/operations https://github.com/humanaios-ui/operations"), [])

    def test_restricted_text_in_claims_blocks_publication(self):
        claims = copy.deepcopy(self.claims)
        claims["claims"][0]["text"] = "contact owner@example.org"
        pub = self.d("pub")
        r = self.run_pub(pub, self.d("w"), claims=claims)
        self.assertEqual((r["outcome"], r["failure_class"]), ("FAILED", "BOUNDARY_ERROR"))
        self.assertFalse(os.path.exists(os.path.join(pub, O.MANIFEST_NAME)))

    def test_all_committed_artifacts_pass_the_allowlist_and_scan(self):
        d = os.path.join(ROOT, "docs", "observatory")
        _, dropped = B.project_facts(load(os.path.join(d, "facts.json")))
        self.assertEqual(dropped, [])
        for name in (O.SVG_NAME, O.MD_NAME, O.MANIFEST_NAME, "observatory-status.json", "observatory-status.svg",
                     "facts.json", "claims.json", "README.md"):
            path = os.path.join(d, name)
            if os.path.exists(path):
                self.assertEqual(B.scan_text(open(path, encoding="utf-8").read()), [], name)

    def test_committed_facts_contain_no_free_text_from_reviewers(self):
        f = load(FACTS)
        allowed = set(B.FACT_ALLOWLIST)
        self.assertLessEqual(set(f), allowed)
        for pr in f["open_prs"]:
            self.assertLessEqual(set(pr), set(B.FACT_ALLOWLIST["open_prs"][0]))


if __name__ == "__main__":
    unittest.main()
