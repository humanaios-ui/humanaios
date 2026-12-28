"""Public/private boundary for the Execution Observatory. Authority effect: NONE.

Allowlist-based: only explicitly permitted fields survive project_facts(); everything else is
dropped and reported by path (never by value). scan_text() is a second, independent check on
everything that is about to be published. Assume anything pushed is public: a draft PR is not a
private boundary.
"""
import re

S = "scalar"  # a permitted scalar (str, int, float, bool, None)
MAX_STR = 300
ALLOWED_REPOS = ("humanaios-ui/humanaios", "humanaios-ui/operations")

_COVER = {"total_available": S, "inspected": S, "omitted": S, "inaccessible": S, "cap": S, "complete": S}
FACT_ALLOWLIST = {
    "schema": S, "repo": S, "default_branch": S, "visibility": S, "observed_sha": S,
    "observed_commit_time": S, "observed_at": S, "tracked_file_count": S,
    "revisions": {"observed_source_sha": S, "collector_revision": S, "collector_dirty": S,
                  "generated_output_revision": S, "current_head": S},
    "collection": {"status": S, "reasons": [S], "started_at": S, "ended_at": S, "api_requests": S,
                   "collection_seconds": S},
    "coverage": {"*": _COVER},
    "head_check": {"current_head": S, "changed_paths_since_observed": [S]},
    "tracked_count_at": {"*": {"count": S, "added_to_observed": S, "removed_to_observed": S}},
    "paths_present": {"*": S},
    "ci_runs": [{"id": S, "name": S, "event": S, "status": S, "conclusion": S, "head_sha": S, "created_at": S}],
    "workflow_files": [S],
    "workflows_registered": [{"name": S, "path": S, "state": S}],
    "open_prs": [{"number": S, "head_sha": S, "draft": S, "author_class": S, "unresolved_threads": S,
                  "outdated_unresolved_threads": S, "resolved_threads": S, "threads_inspected": S,
                  "threads_total": S}],
    "pr_checks": [{"number": S, "pr_head_sha": S, "checks_total": S, "checks_inspected": S, "failed": S,
                   "head_sha_mismatch": S}],
    "observed_head_checks": {"checks_total": S, "checks_inspected": S, "failed": S, "head_sha_mismatch": S},
    "pr_counts": {"*": S},
    "merged_to_non_default_base": [{"number": S, "base": S, "merged_at": S}],
    "open_issues": [{"number": S, "labels": [S]}],
    "authorizations": {"*": {"state": S, "ref": S}},
    "measures": {"*": {"*": S}},
    "authoring_measurements": {"*": S},
}


def _scalar(v):
    return v is None or isinstance(v, (bool, int, float)) or (isinstance(v, str) and len(v) <= MAX_STR)


def _proj(value, spec, path, dropped):
    if spec == S:
        if _scalar(value):
            return value
        dropped.append(path)
        return None
    if isinstance(spec, list):
        if not isinstance(value, list):
            dropped.append(path)
            return []
        return [_proj(v, spec[0], path + "[]", dropped) for v in value]
    if isinstance(spec, dict):
        if value is None and "*" in spec:
            return None  # e.g. an unmeasured value stays UNKNOWN (null)
        if not isinstance(value, dict):
            dropped.append(path)
            return {}
        out = {}
        for k, v in value.items():
            sub = spec.get(k, spec.get("*"))
            if sub is None:
                dropped.append(f"{path}.{k}")
                continue
            out[k] = _proj(v, sub, f"{path}.{k}", dropped)
        return out
    raise ValueError("bad allowlist spec")


def project_facts(facts):
    """Return (projected_facts, dropped_paths). Unknown keys are dropped, never copied."""
    dropped = []
    top = {}
    for k, v in facts.items():
        if k not in FACT_ALLOWLIST:
            dropped.append(k)
            continue
        top[k] = _proj(v, FACT_ALLOWLIST[k], k, dropped)
    return top, sorted(dropped)


_PATTERNS = (
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")),
    ("TOKEN", re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abp]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}"
                         r"|-----BEGIN [A-Z ]*PRIVATE KEY|eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}\.)")),
    ("CREDENTIAL_ASSIGNMENT", re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*[\"']?[A-Za-z0-9/+_-]{8,}")),
    ("LOCAL_PATH", re.compile(r"(/home/[a-z]|/root/|/Users/[A-Za-z]|[A-Za-z]:\\Users\\)")),
    ("INTERNAL_ADDRESS", re.compile(r"\b(10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|localhost:\d+)\b")),
)
_URL = re.compile(r"https?://[^\s\"'<>)\]]+")
_REPO = re.compile(r"humanaios-ui/([A-Za-z0-9._-]+)")
_URL_OK = ("http://www.w3.org/2000/svg",) + tuple(f"https://github.com/{r}" for r in ALLOWED_REPOS)


def scan_text(text):
    """Return sorted finding class codes (never the matched text)."""
    found = set()
    for code, rx in _PATTERNS:
        if rx.search(text):
            found.add(code)
    for u in _URL.findall(text):
        if not any(u.startswith(ok) for ok in _URL_OK):
            found.add("URL_NOT_ALLOWLISTED")
    for m in _REPO.finditer(text):
        name = m.group(1).rstrip(".")
        if f"humanaios-ui/{name}" not in ALLOWED_REPOS:
            found.add("REPO_NOT_ALLOWLISTED")
    return sorted(found)
