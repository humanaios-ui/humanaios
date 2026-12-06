#!/usr/bin/env python3
"""HumanAIOS Execution Observatory (E0): deterministic evidence projection.

Authority effect: NONE. Reads two local JSON inputs (facts.json collected read-only,
claims.json curated) and writes an SVG, a Markdown report and an evidence manifest.
No network, no database, no event bus, no monitoring. Stdlib only.

Pipeline (run_update): (a) identify changed source from an event, (b) find affected
claims and dependencies, (c) choose RECOMPUTE / REUSE / HOLD per claim, (d) validate
the evidence independently of how it was computed, (e) regenerate SVG/report/manifest
into a staging directory, (f) publish only inside the public-safe boundary and only
when publication is explicitly enabled. Failure never touches the last valid snapshot.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import observatory_boundary  # noqa: E402
import observatory_status  # noqa: E402  (independent module, stdlib only)

GENERATOR_VERSION = "observatory-e0-gen/2"
TTL_HOURS = observatory_status.DEFAULT_TTL_HOURS
PUBLISH_GATE = "OBSERVATORY_PUBLISH_ENABLED"
SNAPSHOT_DIR = "docs/observatory"
SVG_NAME = "humanaios-execution-observatory.svg"
MD_NAME = "SYSTEMS_ANALYSIS_REPORT.md"
MANIFEST_NAME = "evidence-manifest.json"
SNAPSHOT_FILES = (SVG_NAME, MD_NAME, MANIFEST_NAME)
STATUS_FILES = (observatory_status.STATUS_JSON, observatory_status.STATUS_SVG)
# Paths the update workflow itself writes. Events touching only these must never retrigger it.
OWN_OUTPUT_PATHS = tuple(f"{SNAPSHOT_DIR}/{n}" for n in SNAPSHOT_FILES + STATUS_FILES)
WORKFLOW_NAME = "observatory-update"
OWN_ACTORS = ("github-actions[bot]",)
SKIP_MARKERS = ("[skip ci]", "[skip observatory]")

OBS_TOKEN = "@@OBSERVED_AT@@"
GEN_TOKEN = "@@GENERATED_AT@@"
MS_TOKEN = "@@GENERATION_MS@@"

RANK = {"GREEN": 0, "BLUE": 1, "AMBER": 2, "GRAY": 3, "RED": 4}
STATUS_TEXT = {
    "GREEN": "VERIFIED IN SCOPE", "AMBER": "INCOMPLETE / CONDITIONAL", "RED": "OBSERVED FAILURE",
    "GRAY": "UNKNOWN / NOT RUN", "BLUE": "INFORMATIONAL / PROPOSED",
}
VERIFICATION = {
    "GREEN": "VERIFIED_IN_SCOPE", "AMBER": "PARTIAL_OR_CONDITIONAL", "RED": "FAILED_OBSERVED",
    "GRAY": "UNKNOWN_OR_NOT_RUN", "BLUE": "INFORMATIONAL_UNVERIFIED",
}
REQUIRED_CLAIM_FIELDS = ("id", "section", "kind", "text", "class", "method", "source_repo", "source_ref",
                         "source_revision", "uncertainty", "ceiling")
SECTIONS = "ABCDEFGHIJKL"
# Event vocabulary. GitHub-native events map onto these; the rest arrive only through
# workflow_dispatch input or periodic reconciliation (no GitHub event exists for them).
GH_EVENT_MAP = {
    "push": "new_commit", "pull_request": "pr_head_changed", "workflow_run": "ci_completed",
    "pull_request_review": "review_finding", "pull_request_review_comment": "review_finding",
    "issues": "issue_resolved",
}
PR_ACTIONS = ("opened", "synchronize", "reopened", "ready_for_review", "edited")
RECONCILE_EVENTS = ("workflow_dispatch", "schedule", "reconcile")
EVENT_TYPES = ("new_commit", "pr_head_changed", "ci_completed", "review_finding", "issue_resolved",
               "authorization_changed", "resource_availability_changed", "experiment_result",
               "human_outcome_observed")
KIND_TRIGGERS = {
    "static": {"new_commit"}, "fact_value": {"new_commit"},
    "ci": {"new_commit", "pr_head_changed", "ci_completed"},
    "review": {"pr_head_changed", "review_finding"},
    "checks": {"new_commit", "pr_head_changed", "ci_completed"},
    "measure": {"experiment_result", "human_outcome_observed"},
    "authorization": {"authorization_changed"},
    "merged_base": {"new_commit", "pr_head_changed"},
    "assertion": {"new_commit", "issue_resolved", "resource_availability_changed"},
}
HOOK_SOURCES = {
    "new_commit": "GitHub push event (existing Actions trigger)",
    "pr_head_changed": "GitHub pull_request opened/synchronize/reopened (existing)",
    "ci_completed": "GitHub workflow_run completed (existing)",
    "review_finding": "GitHub pull_request_review / review_comment (existing); thread resolution has no event",
    "issue_resolved": "GitHub issues opened/closed/reopened (existing)",
    "authorization_changed": "No native event; changes arrive as commits to the authorization facts, or via dispatch",
    "resource_availability_changed": "No native event; dispatch input or reconciliation only",
    "experiment_result": "No native event; dispatch input or reconciliation only",
    "human_outcome_observed": "No native event; human-entered record via dispatch or reconciliation only",
}


class ObservatoryError(Exception):
    def __init__(self, failure_class, message):
        super().__init__(message)
        self.failure_class = failure_class


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def worse(a, b):
    return a if RANK[a] >= RANK[b] else b


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- claim evaluation

def resolve_rev(rev, facts, claims_doc):
    if rev == "@observed":
        return facts["observed_sha"]
    if rev == "@ops":
        return claims_doc.get("ops_revision", "UNKNOWN")
    return rev


def _dotted(obj, path):
    for part in path.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(part)
    return obj


def fact_slice(claim, facts):
    """The exact slice of facts a claim depends on; hashed to decide REUSE."""
    kind, bind = claim["kind"], claim.get("bind", {})
    if kind == "static":
        return {"present": facts.get("paths_present", {}).get(bind.get("path"))}
    if kind == "ci":
        return [[r for r in facts.get("ci_runs", []) if r.get("name") == bind.get("workflow")], facts.get("coverage", {}).get("ci_runs")]
    if kind == "review":
        return [facts.get("open_prs"), facts.get("coverage", {}).get("open_prs"), facts.get("coverage", {}).get("review_threads")]
    if kind == "checks":
        return [facts.get("observed_head_checks"), facts.get("pr_checks"), facts.get("coverage", {}).get("observed_head_check_runs")]
    if kind == "measure":
        return facts.get("measures", {}).get(bind.get("key"))
    if kind == "authorization":
        return facts.get("authorizations", {}).get(bind.get("key"))
    if kind == "fact_value":
        return bind.get("literal", _dotted(facts, bind.get("fact", "")))
    if kind == "merged_base":
        return [facts.get("merged_to_non_default_base"), facts.get("coverage", {}).get("merged_prs")]
    return None


COVERAGE_NEEDS = {
    "ci": ("ci_runs",), "review": ("open_prs", "review_threads"), "checks": ("observed_head_check_runs",),
    "merged_base": ("merged_prs",),
}


def _eval_kind(claim, facts):
    """Evaluate a claim, then cap it at AMBER when the collection it rests on is incomplete or unrecorded."""
    status, summary, hold, value = _eval_kind_core(claim, facts)
    need = COVERAGE_NEEDS.get(claim["kind"], ())
    cov = facts.get("coverage") if isinstance(facts.get("coverage"), dict) else {}
    partial = [n for n in need if not (isinstance(cov.get(n), dict) and cov[n].get("complete") is True)]
    if partial:
        if RANK[status] < RANK["AMBER"]:
            status = "AMBER"
        summary += " [PARTIAL: coverage incomplete or unrecorded for " + ",".join(partial) + "]"
    return status, summary, hold, value


def _eval_kind_core(claim, facts):
    """Return (status, summary, hold_reason, value) for the claim's own evidence."""
    kind, bind, ceiling = claim["kind"], claim.get("bind", {}), claim["ceiling"]
    sha = facts["observed_sha"]
    if kind == "static":
        present = facts.get("paths_present", {}).get(bind.get("path"))
        if present is True:
            return ceiling, "path present at observed revision", None, None
        if present is False:
            return "GRAY", "path ABSENT at observed revision", "cited path missing at observed revision", None
        return "GRAY", "path presence not checked", "path presence unchecked", None
    if kind == "ci":
        runs = [r for r in facts.get("ci_runs", []) if isinstance(r, dict) and r.get("name") == bind.get("workflow")
                and (not bind.get("event") or r.get("event") == bind["event"])]
        if not runs:
            return "GRAY", "no run found at any head (UNKNOWN, not passing)", None, None
        exact = [r for r in runs if r.get("head_sha") == sha]
        if not exact:
            return "GRAY", "STALE: runs exist only for a different head SHA; not valid for observed head", "stale-ci", None
        if any(r.get("status") != "completed" for r in exact):
            return "AMBER", f"{len(exact)} run(s) at exact head not completed", None, None
        bad = [r for r in exact if r.get("conclusion") in ("failure", "timed_out", "cancelled", "startup_failure", "action_required")]
        if bad:
            return "RED", f"{len(bad)} of {len(exact)} run(s) at exact head failed", None, None
        if all(r.get("conclusion") == "success" for r in exact):
            return ceiling, f"{len(exact)} run(s) at exact head, all success", None, None
        return "AMBER", f"{len(exact)} run(s) at exact head with non-success/skipped result", None, None
    if kind == "review":
        prs = facts.get("open_prs")
        if not isinstance(prs, list):
            return "GRAY", "open PR threads not observed (UNKNOWN)", None, None
        cur = [p.get("unresolved_threads") for p in prs if isinstance(p, dict)]
        old = [p.get("outdated_unresolved_threads") for p in prs if isinstance(p, dict)]
        if any(not isinstance(c, int) or isinstance(c, bool) for c in cur + old):
            return "GRAY", "thread count unknown for at least one open PR", None, None
        total, outdated = sum(cur), sum(old)
        n = sum(1 for a_, b_ in zip(cur, old) if a_ + b_ > 0)
        if total + outdated > 0:
            return "AMBER", f"{total} unresolved current + {outdated} unresolved outdated thread(s) on {n} of {len(prs)} open PR(s)", None, total + outdated
        return ceiling, f"0 unresolved (0 outdated) threads across {len(prs)} open PR(s) (scope: observed threads only)", None, 0
    if kind == "checks":
        oc = facts.get("observed_head_checks")
        if not isinstance(oc, dict):
            return "GRAY", "check runs at the observed head not observed (UNKNOWN)", None, None
        prc = [c for c in facts.get("pr_checks", []) if isinstance(c, dict)]
        if oc.get("head_sha_mismatch") or any(c.get("head_sha_mismatch") for c in prc):
            return "GRAY", "STALE: a check run's own head_sha differs from the head it was requested for", "stale-ci", None
        if oc.get("failed"):
            return "RED", f"{oc['failed']} of {oc.get('checks_inspected')} check run(s) at the observed head failed", None, None
        if oc.get("checks_inspected") == 0:
            return "GRAY", "no check runs at the observed head (UNKNOWN, not passing)", None, None
        return ceiling, f"{oc.get('checks_inspected')} check run(s) at the observed head, none failed", None, None
    if kind == "measure":
        v = facts.get("measures", {}).get(bind.get("key"))
        if v is None:
            return "GRAY", "UNKNOWN: not measured", None, None
        if isinstance(v, dict):
            failed = v.get("failed", 0)
            if not isinstance(failed, int) or isinstance(failed, bool) or failed < 0:
                return "GRAY", "malformed measurement value", "malformed measurement", None
            summary = str(v.get("summary", "value recorded"))
            if failed > 0:
                return "RED", summary, None, v
            if claim.get("class") != "OBSERVED_LOCAL" and not v.get("evidence_ref"):
                return "AMBER", "value present without evidence_ref; not promoted", None, v
            return ceiling, summary, None, v
        return "AMBER", "unstructured value; not promoted", None, v
    if kind == "authorization":
        rec = facts.get("authorizations", {}).get(bind.get("key"))
        state = rec.get("state", "UNKNOWN") if isinstance(rec, dict) else "UNKNOWN"
        if state == "REVOKED":
            return "RED", "authorization REVOKED", "authorization revoked", state
        if state == "GRANTED":
            if rec.get("ref"):
                return ceiling, "authorization granted with reference", None, state
            return "AMBER", "grant recorded without reference; not promoted", None, state
        return "GRAY", f"no grant in evidence ({state})", None, state
    if kind == "fact_value":
        val = bind["literal"] if "literal" in bind else _dotted(facts, bind.get("fact", ""))
        if val is None:
            return "GRAY", "value unknown", None, None
        return ceiling, f"value {val}", None, val
    if kind == "merged_base":
        lst = facts.get("merged_to_non_default_base")
        if not isinstance(lst, list):
            return "GRAY", "merge base facts not observed", "merge base unobserved", None
        hit = [m for m in lst if isinstance(m, dict) and m.get("number") == bind.get("pr")]
        if hit:
            return "AMBER", f"CONFLICT: merged into non-default base {hit[0].get('base')}", "state MERGED conflicts with absence from default branch", hit[0].get("base")
        return ceiling, "merged into default branch (or not merged)", None, None
    if kind == "assertion":
        return ceiling, "curated statement; not machine-checked", None, None
    raise ObservatoryError("GENERATION_ERROR", f"unknown claim kind {kind!r}")


def evaluate_claims(facts, claims_doc):
    claims = {c["id"]: c for c in claims_doc["claims"]}
    results, visiting = {}, set()

    def ev(cid):
        if cid in results:
            return results[cid]
        c = claims[cid]
        if cid in visiting:
            raise ObservatoryError("VALIDATION_ERROR", f"dependency cycle at {cid}")
        visiting.add(cid)
        status, summary, hold, value = _eval_kind(c, facts)
        stale = hold == "stale-ci"
        if hold == "stale-ci":
            hold = None
        rev = resolve_rev(c["source_revision"], facts, claims_doc)
        if len(rev) == 40 and c.get("source_repo") == facts.get("repo") and rev != facts["observed_sha"]:
            stale = True
            summary = f"STALE: source revision {rev[:7]} differs from observed {facts['observed_sha'][:7]}; " + summary
        if stale:
            status = worse(status, "AMBER")
        dep_hold = []
        for d in c.get("depends_on", []):
            if d not in claims:
                hold = hold or f"missing dependency {d}"
                status = worse(status, "GRAY")
                continue
            r = ev(d)
            if RANK[r["status"]] >= RANK["GRAY"]:
                status = worse(status, r["status"])
            if r["hold"]:
                dep_hold.append(d)
            if r["stale"]:
                stale = True
        if dep_hold and not hold:
            hold = "dependency on HOLD: " + ",".join(dep_hold)
        results[cid] = {
            "id": cid, "status": status, "summary": summary, "hold": hold, "stale": stale, "conflict": None,
            "value": value, "revision": rev, "slice": fact_slice(c, facts),
        }
        visiting.discard(cid)
        return results[cid]

    for cid in claims:
        ev(cid)
    # conflicting evidence: same group, different non-null values. Both sides are preserved.
    groups = {}
    for c in claims_doc["claims"]:
        if c.get("group") and results[c["id"]]["value"] is not None:
            groups.setdefault(c["group"], []).append(c["id"])
    for gid, ids in groups.items():
        values = {canon(results[i]["value"]) for i in ids}
        if len(values) > 1:
            for i in ids:
                others = ", ".join(f"{j}={results[j]['value']}" for j in ids if j != i)
                results[i]["conflict"] = f"CONFLICT in group {gid}: {others}"
                results[i]["hold"] = results[i]["hold"] or "conflicting evidence"
                results[i]["status"] = worse(results[i]["status"], "AMBER")
    # propagate HOLD/conflict to dependents after conflicts are known
    changed = True
    while changed:
        changed = False
        for c in claims_doc["claims"]:
            r = results[c["id"]]
            if not r["hold"] and any(results[d]["hold"] for d in c.get("depends_on", []) if d in results):
                r["hold"] = "dependency on HOLD"
                changed = True
    return results


# ---------------------------------------------------------------- freshness

def _parse(ts):
    try:
        return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def compute_freshness(facts, now=None):
    """FRESH needs: head recorded and unchanged, COMPLETE collection coverage, observation within TTL."""
    hc = facts.get("head_check")
    sha = facts.get("observed_sha")
    base = {"ttl_hours": TTL_HOURS}
    if not sha or not isinstance(hc, dict) or not hc.get("current_head"):
        return dict(base, status="UNKNOWN", reason="current default-branch head was not recorded")
    col = facts.get("collection")
    if not isinstance(col, dict) or "status" not in col:
        return dict(base, status="UNKNOWN", reason="collection coverage was not recorded")
    head = hc["current_head"]
    changed = hc.get("changed_paths_since_observed")
    own_only = isinstance(changed, list) and bool(changed) and all(p in OWN_OUTPUT_PATHS for p in changed)
    if head != sha and not own_only:
        n = f"{len(changed)} path(s)" if isinstance(changed, list) else "an unknown number of paths"
        return dict(base, status="STALE", reason=f"default branch advanced to {head[:7]}; {n} changed since observed {sha[:7]}")
    if col["status"] != "COMPLETE":
        return dict(base, status="STALE", reason="collection PARTIAL: " + ",".join(col.get("reasons") or ["UNSPECIFIED"]))
    if now is not None:
        t_obs, t_now = _parse(facts.get("observed_at")), _parse(now)
        if t_obs is None or t_now is None:
            return dict(base, status="UNKNOWN", reason="observation time unreadable; TTL cannot be evaluated")
        if t_now > t_obs + timedelta(hours=TTL_HOURS):
            return dict(base, status="STALE", reason=f"observation older than TTL of {TTL_HOURS} h at generation")
    if head == sha:
        return dict(base, status="FRESH", reason="observed SHA equals the default-branch head; collection COMPLETE; within TTL")
    return dict(base, status="FRESH", reason="default branch advanced only by observatory output files; collection COMPLETE; within TTL")


# ---------------------------------------------------------------- event pipeline

def validate_event(event):
    """Return (event_type or None, error or None). Unknown or malformed payloads => HOLD."""
    if not isinstance(event, dict):
        return None, "event payload is not an object"
    name = event.get("event_name")
    if not isinstance(name, str) or not name:
        return None, "event_name missing or not a string"
    for key in ("actor", "message", "action", "workflow_name"):
        if key in event and event[key] is not None and not isinstance(event[key], str):
            return None, f"{key} must be a string"
    paths = event.get("changed_paths")
    if paths is not None and (not isinstance(paths, list) or not all(isinstance(p, str) for p in paths)):
        return None, "changed_paths must be a list of strings"
    if name in RECONCILE_EVENTS:
        return "reconcile", None
    if name in EVENT_TYPES:
        return name, None
    if name in GH_EVENT_MAP:
        if name == "pull_request" and event.get("action") not in PR_ACTIONS:
            return "ignore", None
        return GH_EVENT_MAP[name], None
    return None, f"unsupported event_name {name!r}"


def guard_event(event):
    """Recursion guard. Returns reason string when the event must be ignored."""
    if str(event.get("actor") or "") in OWN_ACTORS:
        return "actor is the workflow's own bot identity"
    if event.get("workflow_name") == WORKFLOW_NAME:
        return "event is completion of the observatory workflow itself"
    msg = str(event.get("message") or "")
    if any(m in msg for m in SKIP_MARKERS):
        return "commit message carries a skip marker"
    paths = event.get("changed_paths") or []
    if paths and all(p in OWN_OUTPUT_PATHS for p in paths):
        return "event touches only observatory output paths"
    return None


def affected_claims(event_type, claims_doc):
    ids = set()
    for c in claims_doc["claims"]:
        trig = set(c.get("triggers") or KIND_TRIGGERS.get(c["kind"], set()))
        if event_type == "reconcile" or event_type in trig:
            ids.add(c["id"])
    changed = True
    while changed:  # transitive dependents
        changed = False
        for c in claims_doc["claims"]:
            if c["id"] not in ids and any(d in ids for d in c.get("depends_on", [])):
                ids.add(c["id"])
                changed = True
    return ids


VOLATILE_COLLECTION = ("started_at", "ended_at", "api_requests", "collection_seconds")


def input_hash(facts, claims_doc):
    f = {k: v for k, v in facts.items() if k != "observed_at"}
    if isinstance(f.get("collection"), dict):  # timings vary between identical observations
        f["collection"] = {k: v for k, v in f["collection"].items() if k not in VOLATILE_COLLECTION}
    return sha256(canon({"facts": f, "claims": claims_doc, "gen": GENERATOR_VERSION}))


def claim_slice_hashes(facts, claims_doc, results):
    claims = {c["id"]: c for c in claims_doc["claims"]}
    memo = {}

    def h(cid):
        if cid not in memo:
            c = claims[cid]
            memo[cid] = sha256(canon([c, results[cid]["slice"], results[cid]["revision"],
                                      [h(d) for d in c.get("depends_on", []) if d in claims]]))
        return memo[cid]

    return {cid: h(cid) for cid in claims}


def decide(claims_doc, results, hashes, affected, prior_manifest):
    prior = {}
    if isinstance(prior_manifest, dict):
        prior = {c.get("id"): c for c in prior_manifest.get("claims", []) if isinstance(c, dict)}
    out = {}
    for c in claims_doc["claims"]:
        cid, r = c["id"], results[c["id"]]
        if r["hold"]:
            out[cid] = ("HOLD", r["hold"])
        elif cid in affected:
            out[cid] = ("RECOMPUTE", "affected by event or reconciliation")
        elif cid in prior and prior[cid].get("slice_hash") == hashes[cid]:
            out[cid] = ("REUSE", "validated: source revision, dependencies and input slice unchanged")
        else:
            out[cid] = ("RECOMPUTE", "no valid prior evidence for this input slice")
    return out


# ---------------------------------------------------------------- model + validation

def section_claims(letter, claims_doc):
    ids = [c["id"] for c in claims_doc["claims"] if c["section"] == letter]
    extra = {
        "B": [c["id"] for c in claims_doc["claims"]],
        "C": [t["claim"] for t in claims_doc.get("timeline", []) if t.get("claim")],
        "D": [n["claim"] for n in claims_doc.get("graph", {}).get("nodes", []) if n.get("claim")],
        "G": [m["claim"] for m in claims_doc.get("matrix", [])] + [m["gap_claim"] for m in claims_doc.get("matrix", [])],
        "H": [f["claim"] for f in claims_doc.get("findings", [])],
        "I": [w["claim"] for w in claims_doc.get("work_items", [])],
        "J": [s["claim"] for s in claims_doc.get("critical_path", [])],
        "K": [c for lv in claims_doc.get("ladder", []) for c in lv["claims"]],
    }.get(letter, [])
    seen, ordered = set(), []
    for i in ids + extra:
        if i not in seen:
            seen.add(i)
            ordered.append(i)
    return ordered


def build_model(facts, claims_doc, prior_manifest, event_type, now_tokens=True, now=None):
    results = evaluate_claims(facts, claims_doc)
    hashes = claim_slice_hashes(facts, claims_doc, results)
    affected = affected_claims(event_type or "reconcile", claims_doc)
    decisions = decide(claims_doc, results, hashes, affected, prior_manifest)
    restricted = {c["id"] for c in claims_doc["claims"] if c.get("restricted")}
    claims = []
    for c in claims_doc["claims"]:
        r, (dec, why) = results[c["id"]], decisions[c["id"]]
        claims.append({
            "id": c["id"], "section": c["section"], "chain": c.get("chain", "UNKNOWN"), "kind": c["kind"],
            "text": c["text"], "classification": c["class"], "method": c["method"],
            "status": r["status"], "status_text": STATUS_TEXT[r["status"]],
            "verification_status": VERIFICATION[r["status"]] + (";STALE" if r["stale"] else "") + (";HOLD" if r["hold"] else ""),
            "summary": r["summary"], "stale": r["stale"], "hold": r["hold"], "conflict": r["conflict"],
            "decision": dec, "decision_reason": why,
            "source_repo": c["source_repo"], "source_ref": c["source_ref"],
            "source_revision": r["revision"], "observed_at": OBS_TOKEN,
            "depends_on": list(c.get("depends_on", [])), "uncertainty": c["uncertainty"],
            "value": r["value"], "slice_hash": hashes[c["id"]], "restricted": c["id"] in restricted,
        })
    public = [c for c in claims if not c["restricted"]]
    fresh = compute_freshness(facts, now)
    by = {c["id"]: c for c in claims}
    ladder = []
    for lv in claims_doc.get("ladder", []):
        sts = [by[i]["status"] for i in lv["claims"] if i in by]
        st = "GRAY" if not sts else max(sts, key=lambda s: RANK[s])
        ladder.append({"level": lv["level"], "status": st, "claims": lv["claims"],
                       "all_green": bool(sts) and all(s == "GREEN" for s in sts)})
    counts = {s: sum(1 for c in public if c["status"] == s) for s in RANK}
    n_hold = sum(1 for c in public if c["hold"])
    n_stale = sum(1 for c in public if c["stale"])
    n_conf = sum(1 for c in public if c["conflict"])
    reached = []
    for lv in ladder:
        if lv["all_green"]:
            reached.append(lv["level"])
        else:
            break
    if counts["RED"] or fresh["status"] != "FRESH" or n_hold or reached != [l["level"] for l in ladder]:
        disposition = "HOLD - NOT READY FOR RELEASE OR ACCEPTANCE (observation only; no authority granted)"
    else:
        disposition = "OBSERVATION COMPLETE - acceptance remains a human decision (no authority granted)"
    sections = []
    for letter in SECTIONS:
        ids = [i for i in section_claims(letter, claims_doc) if i in by and not by[i]["restricted"]]
        sections.append({"section": letter, "claims": len(ids),
                         "reuse": sum(1 for i in ids if by[i]["decision"] == "REUSE"),
                         "recompute": sum(1 for i in ids if by[i]["decision"] == "RECOMPUTE"),
                         "hold": sum(1 for i in ids if by[i]["decision"] == "HOLD")})
    hooks = []
    for ev in EVENT_TYPES:
        hit = sorted(affected_claims(ev, claims_doc))
        hooks.append({"event": ev, "source": HOOK_SOURCES[ev], "affected_count": len(hit),
                      "affected_ids": [i for i in hit if i not in restricted]})
    return {
        "facts": facts, "claims_doc": claims_doc, "claims": claims, "public_claims": public,
        "by_id": by, "freshness": fresh, "ladder": ladder, "counts": counts, "n_hold": n_hold,
        "n_stale": n_stale, "n_conflict": n_conf, "n_restricted": len(claims) - len(public),
        "disposition": disposition, "sections": sections, "hooks": hooks, "event_type": event_type or "reconcile",
        "affected": sorted(affected),
    }


def validate_model(model):
    """Independent re-check of invariants. Does not reuse evaluation helpers' decisions."""
    facts = model["facts"]
    if facts.get("visibility") != "public":
        raise ObservatoryError("BOUNDARY_ERROR", "source repository visibility is not 'public'; refusing public-safe output")
    sha = facts.get("observed_sha")
    if not isinstance(sha, str) or len(sha) != 40:
        raise ObservatoryError("VALIDATION_ERROR", "observed_sha missing or not a full SHA")
    by = model["by_id"]
    for c in model["claims"]:
        for f in ("id", "source_repo", "source_ref", "source_revision", "classification", "verification_status", "uncertainty"):
            if not c.get(f):
                raise ObservatoryError("VALIDATION_ERROR", f"claim {c.get('id')} missing {f}")
        if c["status"] not in RANK:
            raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} has invalid status")
        for d in c["depends_on"]:
            if d not in by and not c["hold"]:
                raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} depends on missing {d} without HOLD")
        if c["status"] == "GREEN":
            if c["stale"] or c["hold"] or c["conflict"]:
                raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} is GREEN while stale/hold/conflict")
            if any(RANK[by[d]["status"]] >= RANK["GRAY"] for d in c["depends_on"] if d in by):
                raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} is GREEN above an unknown/failed dependency")
            if c["kind"] == "ci":
                runs = [r for r in facts.get("ci_runs", []) if r.get("head_sha") == sha]
                if not runs:
                    raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} is GREEN without a run at the exact head")
            if c["kind"] == "measure" and c["value"] is None:
                raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} is GREEN from a missing measurement")
            if c["kind"] == "authorization" and c["value"] != "GRANTED":
                raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} is GREEN without a granted authorization")
        if c["decision"] == "HOLD" and not c["hold"]:
            raise ObservatoryError("VALIDATION_ERROR", f"claim {c['id']} marked HOLD without reason")
    for lv in model["ladder"]:
        if lv["status"] == "GREEN" and not lv["all_green"]:
            raise ObservatoryError("VALIDATION_ERROR", f"ladder level {lv['level']} promoted above its claims")
    if model["disposition"].startswith("OBSERVATION COMPLETE") and (model["counts"]["RED"] or model["n_hold"]):
        raise ObservatoryError("VALIDATION_ERROR", "disposition promoted despite failures/holds")


# ---------------------------------------------------------------- outputs

def build_manifest(model, input_h, key):
    facts = model["facts"]
    return {
        "schema": "observatory-e0-manifest/1",
        "generator_version": GENERATOR_VERSION,
        "authority_effect": "NONE",
        "title": "HumanAIOS - Execution Observatory E0",
        "source": {
            "repo": facts["repo"], "default_branch": facts.get("default_branch"), "visibility": facts["visibility"],
            "observed_sha": facts["observed_sha"], "observed_commit_time": facts.get("observed_commit_time"),
            "observed_at": OBS_TOKEN, "tracked_file_count": facts.get("tracked_file_count"),
            "note": "Bound to the OBSERVED source revision; the commit that stores this file is intentionally not referenced.",
        },
        "freshness": model["freshness"],
        "coverage_status": (facts.get("collection") or {}).get("status", "UNKNOWN"),
        "coverage": facts.get("coverage", {}),
        "collection": dict({k: v for k, v in (facts.get("collection") or {}).items() if k not in VOLATILE_COLLECTION},
                           api_requests="@@API_REQUESTS@@", collection_seconds="@@COLLECTION_SECONDS@@"),
        "revisions": {
            "observed_source_sha": facts["observed_sha"],
            "collector_revision": (facts.get("revisions") or {}).get("collector_revision", "UNKNOWN"),
            "generated_output_revision": "UNASSIGNED_AT_GENERATION (the commit storing this file is deliberately not self-referenced)",
            "current_repository_head": (facts.get("head_check") or {}).get("current_head", "UNKNOWN"),
        },
        "volatile": {"generated_at": GEN_TOKEN, "generation_ms": MS_TOKEN},
        "input_hash": input_h, "idempotency_key": key, "content_hash": "",
        "event_type": model["event_type"], "disposition": model["disposition"],
        "counts": model["counts"], "hold": model["n_hold"], "stale": model["n_stale"],
        "conflicts": model["n_conflict"], "restricted_withheld": model["n_restricted"],
        "ladder": model["ladder"], "sections": model["sections"], "hooks": model["hooks"],
        "claims": model["public_claims"],
        "graph_edges": [dict(e) for e in model["claims_doc"].get("graph", {}).get("edges", [])],
        "measurements": measurements(model),
        "boundary": {"public_safe_only": True, "restricted_claims_withheld": model["n_restricted"],
                     "readme_edited": False, "readme_publication": "requires human public/private boundary review"},
    }


def measurements(model):
    facts, claims = model["facts"], model["public_claims"]
    machine = [c for c in claims if c["kind"] in ("ci", "review", "static", "merged_base", "fact_value", "measure", "authorization")]
    return {
        "source_records_inspected": {
            "ci_runs_at_observed_head": len(facts.get("ci_runs", [])), "open_prs": len(facts.get("open_prs", [])),
            "open_issues": len(facts.get("open_issues", [])), "registered_workflows": len(facts.get("workflows_registered", [])),
            "cited_paths_checked": len(facts.get("paths_present", {})),
            "tracked_paths_listed_not_read": facts.get("tracked_file_count"),
            "operations_repo_tree_paths_listed": "UNKNOWN (not recorded in facts)",
        },
        "claims_total": len(claims), "claims_machine_checked": len(machine),
        "claims_independently_verified": "UNKNOWN (no independent review record exists)",
        "stale_claims_detected": model["n_stale"], "contradictions_preserved": model["n_conflict"] + sum(
            1 for c in claims if c["kind"] == "merged_base" and c["status"] != "GREEN"),
        "hold_claims": model["n_hold"], "decisions": {d: sum(1 for c in claims if c["decision"] == d) for d in ("RECOMPUTE", "REUSE", "HOLD")},
        "generation_ms": MS_TOKEN,
        "authoring": facts.get("authoring_measurements", "UNKNOWN"),
        "human_usefulness": "UNKNOWN (not measured)",
        "dependencies_introduced": "none beyond Python 3 standard library; PyYAML only for the optional workflow-YAML test",
    }


def render_all(model, input_h, key):
    import observatory_e0_render as R
    manifest = build_manifest(model, input_h, key)
    svg = R.render_svg(model, key)
    md = R.render_markdown(model, key)
    return svg, md, manifest


def finalize(svg, md, manifest, observed_at, generated_at, generation_ms, collection=None):
    """Compute the volatility-excluded content hash, then substitute volatile values."""
    tok_manifest = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    content_hash = sha256(svg + "\x00" + md + "\x00" + tok_manifest)
    manifest = dict(manifest, content_hash=content_hash)
    out_manifest = json.dumps(manifest, indent=2, sort_keys=True) + "\n"

    def sub(text):
        return (text.replace(OBS_TOKEN, observed_at).replace(GEN_TOKEN, generated_at)
                .replace(MS_TOKEN, str(generation_ms))
                .replace("@@API_REQUESTS@@", str((collection or {}).get("api_requests", "UNKNOWN")))
                .replace("@@COLLECTION_SECONDS@@", str((collection or {}).get("collection_seconds", "UNKNOWN"))))
    return sub(svg), sub(md), sub(out_manifest), content_hash


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def run_update(facts_path, claims_path, publish_dir, work_dir, event=None, now="1970-01-01T00:00:00Z",
               mode="dry-run", generation_ms=None):
    """Run one pipeline pass. Returns a result dict; never raises for expected failures.

    mode 'dry-run' writes only to work_dir. mode 'publish' additionally replaces the snapshot
    files in publish_dir, and only when the content hash changed.
    """
    t0 = time.perf_counter()
    result = {"outcome": None, "reason": "", "failure_class": "NONE", "published": False, "regenerated": False}
    os.makedirs(work_dir, exist_ok=True)
    prior = None
    try:
        prior = load_json(os.path.join(publish_dir, MANIFEST_NAME))
    except (OSError, ValueError):
        prior = None
    event_type = "reconcile"
    if event is not None:
        event_type, err = validate_event(event)
        if err:
            result.update(outcome="HELD", reason="MALFORMED_EVENT", failure_class="MALFORMED_EVENT")
            observatory_status.write_status(publish_dir, work_dir, "HELD", "MALFORMED_EVENT", now, "MALFORMED_EVENT")
            return result
        if event_type == "ignore":
            result.update(outcome="IGNORED", reason="pull_request action does not change a source head")
            return result
        why = guard_event(event)
        if why:
            result.update(outcome="IGNORED", reason=why)
            return result
    try:
        try:
            facts, claims_doc = load_json(facts_path), load_json(claims_path)
        except (OSError, ValueError):
            raise ObservatoryError("COLLECTION_ERROR", "inputs unreadable")
        projected, dropped = observatory_boundary.project_facts(facts)
        if dropped:
            raise ObservatoryError("BOUNDARY_ERROR", f"{len(dropped)} fact field(s) outside the public allowlist")
        facts = projected
        ih = input_hash(facts, claims_doc)
        key = sha256(f"{facts.get('observed_sha')}:{ih}")
        result["idempotency_key"] = key
        if isinstance(prior, dict) and prior.get("idempotency_key") == key:
            result.update(outcome="NOOP", reason="duplicate: source SHA + input hash already processed")
            observatory_status.write_status(publish_dir, publish_dir if mode == "publish" else work_dir, "UNCHANGED", "NONE", now,
                                            observed_at=facts.get("observed_at"))
            return result
        model = build_model(facts, claims_doc, prior, event_type, now=now)
        validate_model(model)
        svg, md, manifest = render_all(model, ih, key)
        ms = generation_ms if generation_ms is not None else int((time.perf_counter() - t0) * 1000)
        svg, md, mf, chash = finalize(svg, md, manifest, facts["observed_at"], now, ms, facts.get("collection"))
        for text in (svg, md, mf):
            if observatory_boundary.scan_text(text):
                raise ObservatoryError("BOUNDARY_ERROR", "generated output failed the public-boundary scan")
        result["regenerated"] = True
        result["content_hash"] = chash
        for name, text in ((SVG_NAME, svg), (MD_NAME, md), (MANIFEST_NAME, mf)):
            _write(os.path.join(work_dir, name), text)
        if isinstance(prior, dict) and prior.get("content_hash") == chash:
            result.update(outcome="UNCHANGED", reason="regenerated content identical (timestamps excluded); no commit needed")
            observatory_status.write_status(publish_dir, publish_dir if mode == "publish" else work_dir, "UNCHANGED", "NONE", now,
                                            observed_at=facts.get("observed_at"))
            return result
        result.update(outcome="CHANGED", reason="content changed")
        if mode == "publish":
            os.makedirs(publish_dir, exist_ok=True)
            for name in SNAPSHOT_FILES:
                tmp = os.path.join(publish_dir, name + ".tmp")
                shutil.copyfile(os.path.join(work_dir, name), tmp)
                os.replace(tmp, os.path.join(publish_dir, name))
            result["published"] = True
        observatory_status.write_status(publish_dir,
                                        publish_dir if mode == "publish" else work_dir, "OK", "NONE", now,
                                        observed_at=facts["observed_at"] if mode == "publish" else None)
        return result
    except ObservatoryError as exc:
        fc, msg = exc.failure_class, exc.failure_class
    except Exception as exc:  # any generator failure must leave the last valid snapshot untouched
        fc, msg = "GENERATION_ERROR", f"GENERATION_ERROR:{type(exc).__name__}"  # exception text may echo source content
    result.update(outcome="FAILED", reason=msg, failure_class=fc)
    # Status is written by the independent module; it only reads the last published manifest.
    observatory_status.write_status(publish_dir, publish_dir if mode == "publish" else work_dir, "FAILED", fc, now, msg)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--facts", default=f"{SNAPSHOT_DIR}/facts.json")
    ap.add_argument("--claims", default=f"{SNAPSHOT_DIR}/claims.json")
    ap.add_argument("--publish-dir", default=SNAPSHOT_DIR)
    ap.add_argument("--work-dir", required=True, help="staging directory (dry-run artifact)")
    ap.add_argument("--event-file", help="JSON event payload; omit for full regeneration")
    ap.add_argument("--now", help="generation timestamp (UTC); defaults to current time")
    ap.add_argument("--mode", choices=["dry-run", "publish"], default="dry-run")
    ap.add_argument("--generation-ms", type=int, help="override recorded generation time (for reproducible snapshots)")
    args = ap.parse_args(argv)
    if args.mode == "publish" and os.environ.get(PUBLISH_GATE) != "true":
        print("refusing to publish: OBSERVATORY_PUBLISH_ENABLED is not 'true' (dry-run is the default)", file=sys.stderr)
        return 2
    event = None
    if args.event_file:
        try:
            event = load_json(args.event_file)
        except (OSError, ValueError):
            event = "unparseable"
    now = args.now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    res = run_update(args.facts, args.claims, args.publish_dir, args.work_dir, event, now, args.mode, args.generation_ms)
    print(json.dumps(res, sort_keys=True))
    return 1 if res["outcome"] == "FAILED" else 0


if __name__ == "__main__":
    sys.exit(main())
