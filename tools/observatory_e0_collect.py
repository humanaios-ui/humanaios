#!/usr/bin/env python3
"""Read-only fact collector for the HumanAIOS Execution Observatory (E0).

Authority effect: NONE. Uses only read-only `gh api` GET/GraphQL query calls and
local `git` read commands. Writes one JSON facts file. Never mutates GitHub or git.
Requires `gh` authentication with read access (GITHUB_TOKEN/GH_TOKEN is enough).
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone

OWNER_REPO_DEFAULT = "humanaios-ui/humanaios"
OUTPUT_PREFIX = "docs/observatory/"


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def gh_json(args):
    return json.loads(run(["gh"] + args))


def collect(repo, claims_path, previous_facts_path):
    owner, name = repo.split("/")
    meta = gh_json(["api", f"repos/{repo}"])
    default_branch = meta["default_branch"]
    observed_sha = gh_json(["api", f"repos/{repo}/commits/{default_branch}"])["sha"]
    commit_time = gh_json(["api", f"repos/{repo}/commits/{observed_sha}"])["commit"]["committer"]["date"]

    runs = gh_json(["api", f"repos/{repo}/actions/runs?head_sha={observed_sha}&per_page=100"])
    ci_runs = [
        {
            "id": r["id"], "name": r["name"], "event": r["event"], "status": r["status"],
            "conclusion": r["conclusion"], "head_sha": r["head_sha"], "created_at": r["created_at"],
        }
        for r in runs["workflow_runs"]
    ]
    workflows = gh_json(["api", f"repos/{repo}/actions/workflows"])["workflows"]
    workflow_files = sorted(
        p for p in run(["git", "ls-tree", "-r", "--name-only", observed_sha, ".github/workflows"]).split("\n") if p
    )
    tracked = [p for p in run(["git", "ls-tree", "-r", "--name-only", observed_sha]).split("\n") if p]

    prs = gh_json(["pr", "list", "-R", repo, "--state", "open", "--limit", "200",
                   "--json", "number,headRefOid,isDraft,author"])
    q = ('{repository(owner:"%s",name:"%s"){pullRequests(states:OPEN,first:100){nodes{number '
         'reviewThreads(first:100){nodes{isResolved}}}}}}') % (owner, name)
    gql = gh_json(["api", "graphql", "-f", f"query={q}"])
    unresolved = {
        n["number"]: sum(1 for t in n["reviewThreads"]["nodes"] if not t["isResolved"])
        for n in gql["data"]["repository"]["pullRequests"]["nodes"]
    }
    open_prs = [
        {
            "number": p["number"], "head_sha": p["headRefOid"], "draft": p["isDraft"],
            "author_class": "bot" if p["author"]["login"].startswith("app/") or p["author"]["login"].endswith("[bot]") else "human",
            "unresolved_threads": unresolved.get(p["number"]),
        }
        for p in prs
    ]
    merged = gh_json(["pr", "list", "-R", repo, "--state", "merged", "--limit", "200",
                      "--json", "number,baseRefName,mergedAt,title"])
    allprs = gh_json(["pr", "list", "-R", repo, "--state", "all", "--limit", "500", "--json", "number,state"])
    counts = {}
    for p in allprs:
        counts[p["state"]] = counts.get(p["state"], 0) + 1
    issues = gh_json(["issue", "list", "-R", repo, "--state", "open", "--limit", "200",
                      "--json", "number,title,labels"])

    claims = json.load(open(claims_path))
    paths = sorted({c["bind"]["path"] for c in claims["claims"] if c.get("kind") == "static" and "path" in c.get("bind", {})})
    paths_present = {p: (p in set(tracked) or any(t.startswith(p.rstrip("/") + "/") for t in tracked)) for p in paths}

    prev = {}
    try:
        prev = json.load(open(previous_facts_path))
    except (OSError, ValueError):
        pass

    return {
        "schema": "observatory-e0-facts/1",
        "repo": repo,
        "default_branch": default_branch,
        "visibility": meta["visibility"],
        "observed_sha": observed_sha,
        "observed_commit_time": commit_time,
        "observed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "head_check": {"current_head": observed_sha, "changed_paths_since_observed": []},
        "tracked_file_count": len(tracked),
        "paths_present": paths_present,
        "ci_runs": ci_runs,
        "workflow_files": workflow_files,
        "workflows_registered": [{"name": w["name"], "path": w["path"], "state": w["state"]} for w in workflows],
        "open_prs": open_prs,
        "pr_counts": counts,
        "merged_to_non_default_base": [
            {"number": m["number"], "base": m["baseRefName"], "merged_at": m["mergedAt"]}
            for m in merged if m["baseRefName"] != default_branch
        ],
        "open_issues": [{"number": i["number"], "labels": [l["name"] for l in i["labels"]]} for i in issues],
        # Human-maintained blocks are carried over verbatim, never inferred.
        "authorizations": prev.get("authorizations", {}),
        "measures": prev.get("measures", {}),
        "authoring_measurements": prev.get("authoring_measurements", "UNKNOWN"),
    }


def head_check(repo, observed_sha):
    """Re-read the default-branch head and paths changed since the observed SHA (read-only)."""
    meta = gh_json(["api", f"repos/{repo}"])
    head = gh_json(["api", f"repos/{repo}/commits/{meta['default_branch']}"])["sha"]
    if head == observed_sha:
        return {"current_head": head, "changed_paths_since_observed": []}
    cmp = gh_json(["api", f"repos/{repo}/compare/{observed_sha}...{head}"])
    return {"current_head": head, "changed_paths_since_observed": sorted(f["filename"] for f in cmp.get("files", []))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=OWNER_REPO_DEFAULT)
    ap.add_argument("--claims", default="docs/observatory/claims.json")
    ap.add_argument("--previous-facts", default="docs/observatory/facts.json")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    facts = collect(args.repo, args.claims, args.previous_facts)
    facts["head_check"] = head_check(args.repo, facts["observed_sha"])
    with open(args.out, "w") as fh:
        json.dump(facts, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
