#!/usr/bin/env python3
"""Read-only fact collector for the HumanAIOS Execution Observatory (E0).

Authority effect: NONE. Uses only read-only `gh api` GET/GraphQL query calls and
local `git` read commands. Writes one JSON facts file. Never mutates GitHub or git.
Requires `gh` authentication with read access (GITHUB_TOKEN/GH_TOKEN is enough).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

OWNER_REPO_DEFAULT = "humanaios-ui/humanaios"
OUTPUT_PREFIX = "docs/observatory/"


CAPS = {"pages": 5, "page_size": 100, "threads_per_pr": 100, "check_runs_per_head": 100, "ci_run_pages": 3}
MAX_CHECK_HEADS = 25  # open PR heads whose check runs are read


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


class Gh:
    """Counted read-only GitHub reader. A failed call raises CollectError(class code only)."""

    def __init__(self, impl=None):
        self.impl = impl or (lambda args: json.loads(run(["gh"] + args)))
        self.requests = 0

    def __call__(self, args):
        self.requests += 1
        return self.impl(args)


def _cov(total, inspected, cap, inaccessible=0):
    known = isinstance(total, int)
    omitted = max(total - inspected, 0) if known else None
    return {"total_available": total if known else None, "inspected": inspected, "omitted": omitted,
            "inaccessible": inaccessible, "cap": cap,
            "complete": bool(known and omitted == 0 and inaccessible == 0)}


def _gql(gh, query):
    return gh(["api", "graphql", "-f", f"query={query}"])["data"]["repository"]


def _paged(gh, owner, name, field, args, nodes, extra="", caps=CAPS):
    """Cursor-paginate a repository connection up to caps['pages'] pages. Returns (nodes, total)."""
    out, cursor, total = [], None, None
    for _ in range(caps["pages"]):
        after = f', after:"{cursor}"' if cursor else ""
        q = ('{repository(owner:"%s",name:"%s"){%s(%s, first:%d%s){totalCount pageInfo{hasNextPage endCursor} nodes{%s}}}}'
             % (owner, name, field, args, caps["page_size"], after, nodes))
        conn = _gql(gh, q)[field]
        total = conn["totalCount"]
        out.extend(conn["nodes"])
        if not conn["pageInfo"]["hasNextPage"]:
            break
        cursor = conn["pageInfo"]["endCursor"]
    return out, total


def _checks(gh, repo, sha, cap):
    data = gh(["api", f"repos/{repo}/commits/{sha}/check-runs?per_page={cap}"])
    runs = data.get("check_runs", [])
    # each check is judged by its OWN head_sha; the requested SHA is never copied onto it
    mismatch = sum(1 for r in runs if r.get("head_sha") != sha)
    failed = sum(1 for r in runs if r.get("conclusion") in ("failure", "timed_out", "cancelled", "startup_failure", "action_required"))
    return {"checks_total": data.get("total_count"), "checks_inspected": len(runs), "failed": failed, "head_sha_mismatch": mismatch}


def git_revision(rootdir="."):
    try:
        rev = run(["git", "-C", rootdir, "rev-parse", "HEAD"]).strip()
        lines = run(["git", "-C", rootdir, "status", "--porcelain", "--", "tools"]).splitlines()
        dirty = any("__pycache__" not in ln for ln in lines)  # bytecode is not code
    except (OSError, subprocess.CalledProcessError):
        return "UNKNOWN", None
    return rev, dirty


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def collect(repo, claims_path, previous_facts_path, gh=None, git=run, caps=CAPS, now=_now, rev_fn=git_revision):
    gh = gh or Gh()
    started, t0 = now(), time.perf_counter()
    owner, name = repo.split("/")
    reasons, cover = [], {}
    meta = gh(["api", f"repos/{repo}"])
    default_branch = meta["default_branch"]
    observed_sha = gh(["api", f"repos/{repo}/commits/{default_branch}"])["sha"]
    commit_time = gh(["api", f"repos/{repo}/commits/{observed_sha}"])["commit"]["committer"]["date"]

    runs, total_runs = [], None
    for page in range(1, caps["ci_run_pages"] + 1):
        d = gh(["api", f"repos/{repo}/actions/runs?head_sha={observed_sha}&per_page=100&page={page}"])
        total_runs = d.get("total_count")
        runs.extend(d["workflow_runs"])
        if len(runs) >= (total_runs or 0) or not d["workflow_runs"]:
            break
    cover["ci_runs"] = _cov(total_runs, len(runs), caps["ci_run_pages"] * 100)
    ci_runs = [{"id": r["id"], "name": r["name"], "event": r["event"], "status": r["status"],
                "conclusion": r["conclusion"], "head_sha": r["head_sha"], "created_at": r["created_at"]} for r in runs]
    workflows = gh(["api", f"repos/{repo}/actions/workflows?per_page=100"])["workflows"]
    workflow_files = sorted(p for p in git(["git", "ls-tree", "-r", "--name-only", observed_sha, ".github/workflows"]).split("\n") if p)
    tracked = [p for p in git(["git", "ls-tree", "-r", "--name-only", observed_sha]).split("\n") if p]

    prs, total_prs = _paged(gh, owner, name, "pullRequests", "states:OPEN",
                            "number headRefOid isDraft author{__typename login} reviewThreads(first:%d){totalCount nodes{isResolved isOutdated}}"
                            % caps["threads_per_pr"], caps=caps)
    cover["open_prs"] = _cov(total_prs, len(prs), caps["pages"] * caps["page_size"])
    open_prs, t_total, t_seen = [], 0, 0
    for p in prs:
        th = p["reviewThreads"]
        nodes = th["nodes"]
        author = p.get("author") or {}
        login = author.get("login", "")
        t_total += th["totalCount"]
        t_seen += len(nodes)
        open_prs.append({
            "number": p["number"], "head_sha": p["headRefOid"], "draft": p["isDraft"],
            "author_class": "bot" if author.get("__typename") == "Bot" or login.startswith("app/") or login.endswith("[bot]") else "human",
            "unresolved_threads": sum(1 for t in nodes if not t["isResolved"] and not t["isOutdated"]),
            "outdated_unresolved_threads": sum(1 for t in nodes if not t["isResolved"] and t["isOutdated"]),
            "resolved_threads": sum(1 for t in nodes if t["isResolved"]),
            "threads_inspected": len(nodes), "threads_total": th["totalCount"],
        })
    cover["review_threads"] = _cov(t_total, t_seen, caps["threads_per_pr"])

    pr_checks, n_total, n_seen, inacc = [], 0, 0, 0
    for p in open_prs[:MAX_CHECK_HEADS]:
        try:
            c = _checks(gh, repo, p["head_sha"], caps["check_runs_per_head"])
        except Exception:
            inacc += 1
            continue
        n_total += c["checks_total"] or 0
        n_seen += c["checks_inspected"]
        pr_checks.append(dict(number=p["number"], pr_head_sha=p["head_sha"], **c))
    skipped = max(len(open_prs) - MAX_CHECK_HEADS, 0)
    cover["pr_check_runs"] = _cov(n_total, n_seen, caps["check_runs_per_head"], inacc + skipped)
    try:
        observed_checks = _checks(gh, repo, observed_sha, caps["check_runs_per_head"])
        cover["observed_head_check_runs"] = _cov(observed_checks["checks_total"], observed_checks["checks_inspected"], caps["check_runs_per_head"])
    except Exception:
        observed_checks = None
        cover["observed_head_check_runs"] = _cov(None, 0, caps["check_runs_per_head"], 1)

    merged, total_merged = _paged(gh, owner, name, "pullRequests", "states:MERGED, orderBy:{field:UPDATED_AT, direction:DESC}",
                                  "number baseRefName mergedAt", caps=caps)
    cover["merged_prs"] = _cov(total_merged, len(merged), caps["pages"] * caps["page_size"])
    counts = {}
    for state in ("OPEN", "MERGED", "CLOSED"):
        counts[state] = _gql(gh, '{repository(owner:"%s",name:"%s"){pullRequests(states:%s){totalCount}}}' % (owner, name, state))["pullRequests"]["totalCount"]
    issues, total_issues = _paged(gh, owner, name, "issues", "states:OPEN", "number labels(first:20){nodes{name}}", caps=caps)
    cover["open_issues"] = _cov(total_issues, len(issues), caps["pages"] * caps["page_size"])

    claims = json.load(open(claims_path))
    paths = sorted({c["bind"]["path"] for c in claims["claims"] if c.get("kind") == "static" and "path" in c.get("bind", {})})
    tset = set(tracked)
    paths_present = {p: (p in tset or any(t.startswith(p.rstrip("/") + "/") for t in tracked)) for p in paths}
    census = {}
    for rev in claims.get("census_revisions", []):
        try:
            at = {x for x in git(["git", "ls-tree", "-r", "--name-only", rev]).split("\n") if x}
            census[rev] = {"count": len(at), "added_to_observed": len(tset - at), "removed_to_observed": len(at - tset)}
        except Exception:
            census[rev] = {"count": None, "added_to_observed": None, "removed_to_observed": None}

    prev = {}
    try:
        prev = json.load(open(previous_facts_path))
    except (OSError, ValueError):
        pass

    end_head = gh(["api", f"repos/{repo}/commits/{default_branch}"])["sha"]
    changed = []
    if end_head != observed_sha:
        reasons.append("HEAD_MOVED_DURING_COLLECTION")
        cmp = gh(["api", f"repos/{repo}/compare/{observed_sha}...{end_head}"])
        changed = sorted(f["filename"] for f in cmp.get("files", []))
    for k, v in sorted(cover.items()):
        if not v["complete"]:
            reasons.append("INCOMPLETE_" + k.upper())
    collector_rev, dirty = rev_fn()
    if dirty:
        reasons.append("COLLECTOR_DIRTY")
    return {
        "schema": "observatory-e0-facts/2",
        "repo": repo, "default_branch": default_branch, "visibility": meta["visibility"],
        "observed_sha": observed_sha, "observed_commit_time": commit_time, "observed_at": started,
        "revisions": {"observed_source_sha": observed_sha, "collector_revision": collector_rev, "collector_dirty": dirty,
                      "generated_output_revision": "UNASSIGNED_AT_GENERATION", "current_head": end_head},
        "collection": {"status": "COMPLETE" if not reasons else "PARTIAL", "reasons": sorted(set(reasons)),
                       "started_at": started, "ended_at": now(), "api_requests": gh.requests,
                       "collection_seconds": round(time.perf_counter() - t0, 3)},
        "coverage": cover,
        "head_check": {"current_head": end_head, "changed_paths_since_observed": changed},
        "tracked_file_count": len(tracked),
        "tracked_count_at": census,
        "paths_present": paths_present,
        "ci_runs": ci_runs,
        "workflow_files": workflow_files,
        "workflows_registered": [{"name": w["name"], "path": w["path"], "state": w["state"]} for w in workflows],
        "open_prs": open_prs,
        "pr_checks": pr_checks,
        "observed_head_checks": observed_checks,
        "pr_counts": counts,
        "merged_to_non_default_base": [{"number": m["number"], "base": m["baseRefName"], "merged_at": m["mergedAt"]}
                                       for m in merged if m["baseRefName"] != default_branch],
        "open_issues": [{"number": i["number"], "labels": [l["name"] for l in i["labels"]["nodes"]]} for i in issues],
        # Human-maintained blocks are carried over verbatim, never inferred.
        "authorizations": prev.get("authorizations", {}),
        "measures": prev.get("measures", {}),
        "authoring_measurements": prev.get("authoring_measurements", {}),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=OWNER_REPO_DEFAULT)
    ap.add_argument("--claims", default="docs/observatory/claims.json")
    ap.add_argument("--previous-facts", default="docs/observatory/facts.json")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import observatory_boundary
    facts = collect(args.repo, args.claims, args.previous_facts)
    facts, dropped = observatory_boundary.project_facts(facts)  # allowlist projection before anything is written
    if dropped:
        print(f"allowlist dropped {len(dropped)} field path(s)", file=sys.stderr)
    with open(args.out, "w") as fh:
        json.dump(facts, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
