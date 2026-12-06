"""Tests for the Execution Observatory generator, pipeline guards and disabled-by-default workflow.

Negative fixtures mutate a copy of the real facts/claims and assert that ONLY the appropriate
claims change and that nothing is silently promoted. Stdlib unittest; PyYAML optional.
"""
import copy
import json
import os
import re
import shutil
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import observatory_e0 as O  # noqa: E402
import observatory_status as S  # noqa: E402

FACTS = os.path.join(ROOT, "docs", "observatory", "facts.json")
CLAIMS = os.path.join(ROOT, "docs", "observatory", "claims.json")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "observatory-update.yml")
SCRATCH = os.path.join(ROOT, ".observatory_test_scratch")
NOW = "2026-12-06T23:00:00Z"
MESH = "Mesh-Sync-Batch — Decision Dispatch (CNS)"


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def model(facts, claims, event="reconcile"):
    m = O.build_model(facts, claims, None, event)
    O.validate_model(m)
    return m


def statuses(m):
    return {c["id"]: c["status"] for c in m["claims"]}


class Base(unittest.TestCase):
    def setUp(self):
        self.facts, self.claims = load(FACTS), load(CLAIMS)
        self.base = model(self.facts, self.claims)
        shutil.rmtree(SCRATCH, ignore_errors=True)
        os.makedirs(SCRATCH)
        self.addCleanup(shutil.rmtree, SCRATCH, True)

    def d(self, name):
        p = os.path.join(SCRATCH, name)
        os.makedirs(p, exist_ok=True)
        return p

    def write_inputs(self, facts=None, claims=None):
        fp, cp = os.path.join(SCRATCH, "facts.json"), os.path.join(SCRATCH, "claims.json")
        json.dump(facts or self.facts, open(fp, "w"))
        json.dump(claims or self.claims, open(cp, "w"))
        return fp, cp

    def run_pub(self, pub, work, facts=None, claims=None, event=None, now=NOW, mode="publish"):
        fp, cp = self.write_inputs(facts, claims)
        return O.run_update(fp, cp, pub, work, event, now, mode, 0)

    def changed(self, other):
        a, b = statuses(self.base), statuses(other)
        return {i for i in a if a[i] != b.get(i)}

    def dependents(self, cid):
        out, grow = {cid}, True
        while grow:
            grow = False
            for c in self.claims["claims"]:
                if c["id"] not in out and any(x in out for x in c.get("depends_on", [])):
                    out.add(c["id"])
                    grow = True
        return out


class TestClaimResponses(Base):
    def test_baseline_never_promotes(self):
        m = self.base
        self.assertTrue(m["disposition"].startswith("HOLD"))
        by = statuses(m)
        for i in ("indep-verif", "human-accept", "authz-deploy", "outcome-human", "outcome-net", "match-delivery", "workload-human"):
            self.assertEqual(by[i], "GRAY", i)

    def test_failed_ci_changes_only_that_claim_and_dependents(self):
        f = copy.deepcopy(self.facts)
        for r in f["ci_runs"]:
            if r["name"] == MESH:
                r["conclusion"] = "failure"
        m = model(f, self.claims)
        self.assertEqual(statuses(m)["ci-meshsync"], "RED")
        self.assertTrue(self.changed(m) <= self.dependents("ci-meshsync"))
        self.assertIn("ci-meshsync", self.changed(m))
        self.assertFalse(m["ladder"][2]["all_green"])

    def test_ci_head_sha_mismatch_is_stale_not_green(self):
        f = copy.deepcopy(self.facts)
        for r in f["ci_runs"]:
            r["head_sha"] = "0" * 40
        m = model(f, self.claims)
        c = m["by_id"]["ci-meshsync"]
        self.assertNotEqual(c["status"], "GREEN")
        self.assertTrue(c["stale"])
        self.assertIn("STALE", c["summary"])

    def test_missing_ci_is_unknown_not_pass(self):
        f = copy.deepcopy(self.facts)
        f["ci_runs"] = []
        self.assertEqual(statuses(model(f, self.claims))["ci-meshsync"], "GRAY")

    def test_new_unresolved_review_thread(self):
        f = copy.deepcopy(self.facts)
        for p in f["open_prs"]:
            p["unresolved_threads"] = 0
        self.assertEqual(statuses(model(f, self.claims))["review-open"], "GREEN")
        f["open_prs"][0]["unresolved_threads"] = 1
        m = model(f, self.claims)
        self.assertEqual(statuses(m)["review-open"], "AMBER")
        self.assertIn("1 unresolved", m["by_id"]["review-open"]["summary"])

    def test_unknown_review_count_is_unknown(self):
        f = copy.deepcopy(self.facts)
        f["open_prs"][0]["unresolved_threads"] = None
        self.assertEqual(statuses(model(f, self.claims))["review-open"], "GRAY")

    def test_outdated_source_revision_makes_snapshot_stale(self):
        f = copy.deepcopy(self.facts)
        f["head_check"] = {"current_head": "f" * 40, "changed_paths_since_observed": ["src/x.py"]}
        m = model(f, self.claims)
        self.assertEqual(m["freshness"]["status"], "STALE")
        self.assertTrue(m["disposition"].startswith("HOLD"))
        c = copy.deepcopy(self.claims)
        c["claims"][0]["source_revision"] = "a" * 40
        m2 = model(self.facts, c)
        self.assertTrue(m2["claims"][0]["stale"])
        self.assertEqual(self.base["claims"][0]["status"], "BLUE")
        self.assertEqual(m2["claims"][0]["status"], "AMBER")  # stale evidence is demoted

    def test_head_advanced_only_by_own_outputs_stays_fresh(self):
        f = copy.deepcopy(self.facts)
        f["head_check"] = {"current_head": "f" * 40, "changed_paths_since_observed": list(O.OWN_OUTPUT_PATHS[:2])}
        self.assertEqual(O.compute_freshness(f)["status"], "FRESH")

    def test_missing_head_info_is_unknown(self):
        f = copy.deepcopy(self.facts)
        f.pop("head_check")
        self.assertEqual(O.compute_freshness(f)["status"], "UNKNOWN")

    def test_census_count_reconciled_not_conflicting(self):
        by = self.base["by_id"]
        self.assertEqual(by["census-doc"]["value"], by["count-at-census-rev"]["value"])
        self.assertEqual(by["census-drift"]["value"], 6)
        self.assertEqual(by["census-doc"]["value"] + by["census-drift"]["value"], by["count-tracked"]["value"])
        self.assertIsNone(by["census-doc"]["conflict"])

    def test_conflicting_evidence_preserved_as_hold(self):
        claims = copy.deepcopy(self.claims)
        for c in claims["claims"]:
            if c["id"] == "count-tracked":
                c["group"] = "census-pinned-count"  # incompatible cohorts forced into one group
        m = model(self.facts, claims)
        a, b = m["by_id"]["census-doc"], m["by_id"]["count-tracked"]
        self.assertNotEqual(a["value"], b["value"])
        self.assertTrue(a["conflict"] and b["conflict"])
        self.assertEqual((a["decision"], b["decision"]), ("HOLD", "HOLD"))
        self.assertIn("976", b["conflict"])
        self.assertIn("982", a["conflict"])
        f = copy.deepcopy(self.facts)
        f["tracked_file_count"] = 976
        m2 = model(f, self.claims)
        self.assertIsNone(m2["by_id"]["census-doc"]["conflict"])

    def test_unknown_measurement_not_zero(self):
        f = copy.deepcopy(self.facts)
        f["measures"]["bridge_security_tests_local"] = None
        m = model(f, self.claims)
        c = m["by_id"]["test-bridge-local"]
        self.assertEqual(c["status"], "GRAY")
        self.assertIsNone(c["value"])
        self.assertIn("UNKNOWN", c["summary"])

    def test_failed_measurement_is_red(self):
        self.assertEqual(self.base["by_id"]["test-gates-local"]["status"], "RED")

    def test_measure_without_evidence_ref_not_promoted(self):
        f = copy.deepcopy(self.facts)
        f["measures"]["human_acceptance"] = {"failed": 0, "summary": "accepted"}
        self.assertEqual(statuses(model(f, self.claims))["human-accept"], "AMBER")
        f["measures"]["human_acceptance"]["evidence_ref"] = "humanaios-ui/operations#1"
        self.assertEqual(statuses(model(f, self.claims))["human-accept"], "GREEN")

    def test_revoked_authorization(self):
        f = copy.deepcopy(self.facts)
        f["authorizations"]["deployment"] = {"state": "REVOKED"}
        m = model(f, self.claims)
        c = m["by_id"]["authz-deploy"]
        self.assertEqual(c["status"], "RED")
        self.assertTrue(c["hold"])
        self.assertTrue(m["disposition"].startswith("HOLD"))
        f["authorizations"]["deployment"] = {"state": "GRANTED"}
        self.assertEqual(statuses(model(f, self.claims))["authz-deploy"], "AMBER")

    def test_missing_dependency_is_hold(self):
        c = copy.deepcopy(self.claims)
        c["claims"][0]["depends_on"] = ["does-not-exist"]
        m = model(self.facts, c)
        self.assertEqual(m["claims"][0]["decision"], "HOLD")
        self.assertIn("missing dependency", m["claims"][0]["hold"])
        self.assertNotEqual(m["claims"][0]["status"], "GREEN")

    def test_dependency_cycle_fails_validation(self):
        c = copy.deepcopy(self.claims)
        c["claims"][0]["depends_on"] = [c["claims"][1]["id"]]
        c["claims"][1]["depends_on"] = [c["claims"][0]["id"]]
        with self.assertRaises(O.ObservatoryError):
            O.build_model(self.facts, c, None, "reconcile")

    def test_validator_rejects_tampered_green(self):
        m = copy.deepcopy(self.base)
        c = next(c for c in m["claims"] if c["id"] == "ci-docctl")
        c["status"] = "GREEN"
        m["by_id"] = {x["id"]: x for x in m["claims"]}
        f = m["facts"]
        f["ci_runs"] = [r for r in f["ci_runs"] if r["head_sha"] != f["observed_sha"]]
        with self.assertRaises(O.ObservatoryError):
            O.validate_model(m)

    def test_private_visibility_blocks_output(self):
        f = copy.deepcopy(self.facts)
        f["visibility"] = "private"
        with self.assertRaises(O.ObservatoryError) as cm:
            O.validate_model(O.build_model(f, self.claims, None, "reconcile"))
        self.assertEqual(cm.exception.failure_class, "BOUNDARY_ERROR")

    def test_restricted_claims_withheld(self):
        c = copy.deepcopy(self.claims)
        c["claims"][0]["restricted"] = True
        c["claims"][0]["text"] = "SECRET-PRIVATE-TEXT"
        m = model(self.facts, c)
        svg, md, mf = O.render_all(m, "x", "y")
        self.assertNotIn("SECRET-PRIVATE-TEXT", svg + md + json.dumps(mf))
        self.assertEqual(m["n_restricted"], 1)


class TestRendering(Base):
    def render(self, claims=None):
        m = model(self.facts, claims or self.claims)
        svg, md, mf = O.render_all(m, "ih", "key")
        return O.finalize(svg, md, mf, "2026-12-06T22:02:01Z", NOW, 0)

    def test_svg_wellformed_and_safe(self):
        svg, _, _, _ = self.render()
        root = ET.fromstring(svg)
        names = {e.tag.split("}")[-1] for e in root.iter()}
        self.assertFalse(names & {"script", "foreignObject", "style", "image", "a", "use", "iframe", "link"})
        for e in root.iter():
            for k, v in e.attrib.items():
                kl = k.split("}")[-1].lower()
                self.assertFalse(kl.startswith("on"), k)
                self.assertNotIn(kl, ("href", "src"))
                self.assertNotRegex(v, r"(?i)https?://|javascript:|url\(")
        self.assertIsNotNone(root.find("{http://www.w3.org/2000/svg}title"))
        self.assertIn("viewBox", root.attrib)
        self.assertNotIn("@@", svg)

    def test_malformed_source_content_is_escaped(self):
        c = copy.deepcopy(self.claims)
        evil = '<script>alert(1)</script> & "q" \x00\x07 <img src=x onerror=1> | `tick` ]]>'
        c["claims"][0]["text"] = evil
        c["claims"][0]["uncertainty"] = evil
        c["timeline"][0]["label"] = evil
        svg, md, mf, _ = self.render(c)
        root = ET.fromstring(svg)  # still well-formed
        self.assertFalse([e for e in root.iter() if e.tag.split("}")[-1] in ("script", "img")])
        self.assertNotIn("<script", svg)
        self.assertNotIn("\x00", svg + md)
        self.assertNotIn("<script", md)
        self.assertIn("\\|", md)
        json.loads(mf)

    def test_deterministic_output(self):
        a, b = self.render(), self.render()
        self.assertEqual(a, b)

    def test_freshness_embedded_everywhere(self):
        svg, md, mf, _ = self.render()
        sha = self.facts["observed_sha"]
        for text in (svg, md, mf):
            self.assertIn(sha, text)
            self.assertIn("FRESH", text)
            self.assertIn("2026-12-06T22:02:01Z", text)
            self.assertIn(NOW, text)
        j = json.loads(mf)
        self.assertEqual(j["source"]["observed_sha"], sha)
        self.assertEqual(j["freshness"]["status"], "FRESH")
        self.assertNotIn("output_commit", mf)

    def test_every_claim_has_provenance(self):
        j = json.loads(self.render()[2])
        for c in j["claims"]:
            for k in ("source_repo", "source_ref", "source_revision", "observed_at", "classification",
                      "verification_status", "depends_on", "uncertainty"):
                self.assertIn(k, c)
                self.assertNotEqual(c[k], None)

    def test_status_never_color_alone(self):
        svg = self.render()[0]
        for word in ("FAILED", "UNKNOWN", "INCOMPLETE", "INFO"):
            self.assertIn(word, svg)

    def test_contradictions_visible_in_report(self):
        md = self.render()[1]
        self.assertIn("976", md)
        self.assertIn("982", md)
        self.assertIn("CONFLICT", md)

    def test_generation_timestamp_excluded_from_content_hash(self):
        m = model(self.facts, self.claims)
        a = O.finalize(*O.render_all(m, "ih", "key"), "o", "2026-01-01T00:00:00Z", 5)
        b = O.finalize(*O.render_all(m, "ih", "key"), "o2", "2027-01-01T00:00:00Z", 900)
        self.assertEqual(a[3], b[3])
        self.assertNotEqual(a[0], b[0])


class TestPipelineGuards(Base):
    def test_default_is_dry_run_and_publish_needs_env(self):
        pub, work = self.d("pub"), self.d("work")
        r = self.run_pub(pub, work, mode="dry-run")
        self.assertEqual(r["outcome"], "CHANGED")
        self.assertFalse(r["published"])
        self.assertFalse(os.path.exists(os.path.join(pub, O.SVG_NAME)))
        os.environ.pop("OBSERVATORY_PUBLISH", None)
        self.assertEqual(O.main(["--work-dir", work, "--facts", FACTS, "--claims", CLAIMS, "--mode", "publish",
                                 "--publish-dir", pub]), 2)

    def test_duplicate_event_is_noop(self):
        pub, work = self.d("pub"), self.d("work")
        r1 = self.run_pub(pub, work)
        self.assertTrue(r1["published"])
        before = {n: open(os.path.join(pub, n), "rb").read() for n in O.SNAPSHOT_FILES}
        r2 = self.run_pub(pub, work, event={"event_name": "push"}, now="2026-12-07T01:00:00Z")
        self.assertEqual(r2["outcome"], "NOOP")
        self.assertFalse(r2["published"])
        self.assertEqual(before, {n: open(os.path.join(pub, n), "rb").read() for n in O.SNAPSHOT_FILES})

    def test_unchanged_inputs_only_observation_time_differs_no_commit(self):
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        f = copy.deepcopy(self.facts)
        f["observed_at"] = "2027-01-01T00:00:00Z"
        r = self.run_pub(pub, work, facts=f, now="2027-01-01T00:00:05Z")
        self.assertEqual(r["outcome"], "NOOP")
        self.assertFalse(r["published"])

    def test_changed_inputs_do_change_and_publish(self):
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        f = copy.deepcopy(self.facts)
        f["open_prs"][0]["unresolved_threads"] = 3
        r = self.run_pub(pub, work, facts=f, event={"event_name": "pull_request_review"})
        self.assertEqual(r["outcome"], "CHANGED")
        self.assertTrue(r["published"])

    def test_own_output_event_does_not_retrigger(self):
        for ev in ({"event_name": "push", "changed_paths": list(O.OWN_OUTPUT_PATHS)},
                   {"event_name": "push", "actor": "github-actions[bot]"},
                   {"event_name": "push", "message": "observatory: refresh [skip ci]"},
                   {"event_name": "workflow_run", "workflow_name": O.WORKFLOW_NAME}):
            pub, work = self.d("p"), self.d("w")
            r = self.run_pub(pub, work, event=ev)
            self.assertEqual(r["outcome"], "IGNORED", ev)
            self.assertFalse(r["regenerated"])
            shutil.rmtree(pub)
            shutil.rmtree(work)

    def test_mixed_paths_and_dependabot_are_not_ignored(self):
        self.assertIsNone(O.guard_event({"event_name": "push", "changed_paths": [O.OWN_OUTPUT_PATHS[0], "src/a.py"]}))
        self.assertIsNone(O.guard_event({"event_name": "pull_request", "actor": "dependabot[bot]"}))

    def test_pull_request_edit_without_head_change_ignored_action(self):
        self.assertEqual(O.validate_event({"event_name": "pull_request", "action": "labeled"}), ("ignore", None))
        self.assertEqual(O.validate_event({"event_name": "pull_request", "action": "synchronize"}), ("pr_head_changed", None))

    def test_malformed_event_payload_holds(self):
        bad = ["unparseable", [], {}, {"event_name": 5}, {"event_name": "weird"}, {"event_name": "push", "changed_paths": "x"},
               {"event_name": "push", "changed_paths": [1]}, {"event_name": "push", "actor": 7}]
        for ev in bad:
            pub, work = self.d("p"), self.d("w")
            r = self.run_pub(pub, work, event=ev)
            self.assertEqual(r["outcome"], "HELD", ev)
            self.assertEqual(r["failure_class"], "MALFORMED_EVENT")
            self.assertFalse(os.path.exists(os.path.join(pub, O.SVG_NAME)))
            shutil.rmtree(pub)
            shutil.rmtree(work)

    def test_event_selects_affected_claims_only(self):
        ci = O.affected_claims("ci_completed", self.claims)
        self.assertIn("ci-docctl", ci)
        self.assertIn("wf-invalid", ci)  # transitive dependent
        self.assertNotIn("res-api", ci)
        self.assertNotIn("test-gates-local", ci)
        self.assertEqual(len(O.affected_claims("reconcile", self.claims)), len(self.claims["claims"]))

    def test_reuse_only_when_slice_unchanged(self):
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        prior = load(os.path.join(pub, O.MANIFEST_NAME))
        m = O.build_model(self.facts, self.claims, prior, "ci_completed")
        dec = {c["id"]: c["decision"] for c in m["claims"]}
        self.assertEqual(dec["res-api"], "REUSE")
        self.assertEqual(dec["ci-docctl"], "RECOMPUTE")
        self.assertEqual(dec["census-doc"], "REUSE")
        f = copy.deepcopy(self.facts)
        f["paths_present"][self.claims["claims"][4]["bind"]["path"]] = False
        m2 = O.build_model(f, self.claims, prior, "ci_completed")
        self.assertNotEqual({c["id"]: c["decision"] for c in m2["claims"]}["res-api"], "REUSE")

    def test_generator_failure_preserves_last_snapshot_and_shows_stale(self):
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        before = {n: open(os.path.join(pub, n), "rb").read() for n in O.SNAPSHOT_FILES}
        f = copy.deepcopy(self.facts)
        f["open_prs"][0]["unresolved_threads"] = 9  # would otherwise change output
        orig = O.render_all

        def boom(*a, **k):
            raise RuntimeError("renderer exploded")
        O.render_all = boom
        try:
            r = self.run_pub(pub, work, facts=f, now="2026-12-07T02:00:00Z")
        finally:
            O.render_all = orig
        self.assertEqual((r["outcome"], r["failure_class"]), ("FAILED", "GENERATION_ERROR"))
        self.assertEqual(before, {n: open(os.path.join(pub, n), "rb").read() for n in O.SNAPSHOT_FILES})
        st = load(os.path.join(pub, S.STATUS_JSON))
        self.assertEqual(st["state"], "STALE_LAST_VALID")
        self.assertEqual(st["last_valid_source_sha"], self.facts["observed_sha"])
        self.assertEqual(st["failure_class"], "GENERATION_ERROR")
        svg = open(os.path.join(pub, S.STATUS_SVG), encoding="utf-8").read()
        ET.fromstring(svg)
        self.assertIn("STALE", svg)
        self.assertIn(self.facts["observed_sha"][:12], svg)
        self.assertIn("GENERATION_ERROR", svg)

    def test_validation_failure_preserves_snapshot(self):
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        before = open(os.path.join(pub, O.MANIFEST_NAME), "rb").read()
        f = copy.deepcopy(self.facts)
        f["visibility"] = "private"
        r = self.run_pub(pub, work, facts=f)
        self.assertEqual((r["outcome"], r["failure_class"]), ("FAILED", "BOUNDARY_ERROR"))
        self.assertEqual(before, open(os.path.join(pub, O.MANIFEST_NAME), "rb").read())

    def test_unreadable_inputs_fail_without_touching_snapshot(self):
        pub, work = self.d("pub"), self.d("work")
        self.run_pub(pub, work)
        before = open(os.path.join(pub, O.SVG_NAME), "rb").read()
        r = O.run_update(os.path.join(SCRATCH, "missing.json"), CLAIMS, pub, work, None, NOW, "publish", 0)
        self.assertEqual((r["outcome"], r["failure_class"]), ("FAILED", "COLLECTION_ERROR"))
        self.assertEqual(before, open(os.path.join(pub, O.SVG_NAME), "rb").read())

    def test_status_indicator_is_independent_of_generator(self):
        pub = self.d("pub")
        st = S.write_status(pub, pub, "FAILED", "COLLECTION_ERROR", NOW, "no manifest")
        self.assertEqual(st["state"], "UNKNOWN")  # no valid snapshot: absence is UNKNOWN, never CURRENT
        self.assertEqual(st["last_valid_source_sha"], "UNKNOWN")
        src = open(os.path.join(ROOT, "tools", "observatory_status.py"), encoding="utf-8").read()
        self.assertNotRegex(src, r"(?m)^\s*(import|from)\s+observatory_e0")

    def test_status_handles_corrupt_manifest(self):
        pub = self.d("pub")
        open(os.path.join(pub, O.MANIFEST_NAME), "w").write("{not json")
        st = S.write_status(pub, pub, "OK", "NONE", NOW)
        self.assertEqual(st["last_valid_source_sha"], "UNKNOWN")
        self.assertNotEqual(st["state"], "CURRENT")


class TestWorkflow(unittest.TestCase):
    def setUp(self):
        self.text = open(WORKFLOW, encoding="utf-8").read()
        self.active = "\n".join(l for l in self.text.splitlines() if not l.lstrip().startswith("#"))

    def test_schedule_disabled_and_marked(self):
        self.assertIsNone(re.search(r"(?m)^\s*schedule:", self.active))
        self.assertRegex(self.text, r"(?m)^\s*#\s*schedule:.*REQUIRES EXPLICIT AUTHORIZATION")

    def test_jobs_gated_by_variables(self):
        jobs = re.split(r"(?m)^  (?=[a-z_]+:\n)", self.active.split("\njobs:\n", 1)[1])
        gated = [j for j in jobs if re.search(r"(?m)^    if:", j)]
        self.assertEqual(len(gated), 2)
        for j in gated:
            self.assertIn("vars.OBSERVATORY_DRYRUN_ENABLED == 'true'", j)
            self.assertIn("vars.OBSERVATORY_EVENTS_ENABLED == 'true'", j)
        self.assertNotRegex(self.active, r"OBSERVATORY_\w+:\s*['\"]?true")  # no gate is defined here

    def test_no_write_permissions_or_secrets_or_publish_step(self):
        self.assertNotRegex(self.active, r":\s*write\b")
        self.assertNotIn("secrets.", self.active)
        self.assertNotRegex(self.active, r"git (commit|push)")
        self.assertNotIn("--mode publish", self.active)
        self.assertNotIn("OBSERVATORY_PUBLISH", self.active)  # publication gate appears only in the commented block
        self.assertNotIn("environment:", self.active)
        self.assertRegex(self.active, r"(?m)^permissions:\n  contents: read\n")

    def test_dispatch_is_dry_run_only(self):
        self.assertIn("--mode dry-run", self.active)
        self.assertNotRegex(self.active, r"publish_mode|mode:\s*publish")

    def test_actions_pinned_by_sha(self):
        uses = re.findall(r"(?m)^\s*uses:\s*(\S+)", self.active)
        self.assertTrue(uses)
        for u in uses:
            self.assertRegex(u, r"@[0-9a-f]{40}$")

    def test_recursion_guards_mirror_generator(self):
        ignored = re.findall(r'(?m)^\s*-\s*"(docs/observatory/[^"]+)"', self.active)
        self.assertEqual(set(ignored), set(O.OWN_OUTPUT_PATHS))
        self.assertIn("github.actor != 'github-actions[bot]'", self.active)
        self.assertIn("[skip ci]", self.active)
        self.assertRegex(self.active, r"cancel-in-progress: true")
        self.assertRegex(self.active, r"(?m)^concurrency:")
        self.assertNotIn(O.WORKFLOW_NAME, re.search(r"workflows:\n((?:\s+- .*\n)+)", self.active).group(1))

    def test_status_job_runs_always_and_is_separate(self):
        self.assertRegex(self.active, r"(?m)^  status:\n(?:.*\n)*?    if: >-\n      always\(\)")
        self.assertIn("tools/observatory_ci.py status", self.active)

    def test_event_triggers_present(self):
        for t in ("workflow_dispatch:", "push:", "pull_request:", "workflow_run:", "issues:", "pull_request_review:"):
            self.assertIn("\n  " + t, self.active)

    def test_yaml_parses_if_available(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed; text-level assertions above apply")
        doc = yaml.safe_load(self.text)
        triggers = doc.get(True, doc.get("on"))  # YAML 1.1 reads 'on' as True
        self.assertNotIn("schedule", triggers)
        self.assertEqual(doc["permissions"], {"contents": "read"})
        for job in doc["jobs"].values():
            self.assertIn("OBSERVATORY_DRYRUN_ENABLED", job["if"])
            self.assertIn("OBSERVATORY_EVENTS_ENABLED", job["if"])
            self.assertNotIn("write", json.dumps(job.get("permissions", {})))


if __name__ == "__main__":
    unittest.main()
