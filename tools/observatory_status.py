#!/usr/bin/env python3
"""Independent freshness/status indicator for the HumanAIOS Execution Observatory (E0).

Deliberately stdlib-only and NOT dependent on tools/observatory_e0.py, so a status
file can still be written when the main generator is broken. Authority effect: NONE.

It reads only the last published manifest (defensively) and writes two small files:
observatory-status.json and observatory-status.svg. It never edits snapshot files.
Failure is never shown by color alone: the badge carries a text label and a shape.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

STATUS_JSON = "observatory-status.json"
STATUS_SVG = "observatory-status.svg"
MANIFEST = "evidence-manifest.json"
FAILURE_CLASSES = (
    "NONE", "GENERATION_ERROR", "VALIDATION_ERROR", "BOUNDARY_ERROR", "COLLECTION_ERROR",
    "MALFORMED_EVENT", "UNKNOWN",
)
DEFAULT_TTL_HOURS = 24
KNOWN_OUTCOMES = ("OK", "UNCHANGED", "FAILED", "HELD", "CANCELLED", "SKIPPED", "IGNORED")
_BAD_XML = re.compile("[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd]")
_SHA = re.compile(r"^[0-9a-f]{40}$")


def clean(value, limit=120):
    text = _BAD_XML.sub("", str(value))[:limit]
    return escape(text, {'"': "&quot;"})


def read_last_valid(snapshot_dir):
    """Return facts about the last published manifest; UNKNOWN fields when unreadable."""
    path = os.path.join(snapshot_dir, MANIFEST)
    try:
        with open(path, encoding="utf-8") as fh:
            manifest = json.load(fh)
        sha = manifest["source"]["observed_sha"]
        if not isinstance(sha, str) or not _SHA.match(sha):
            raise ValueError("bad sha")
        fr = manifest.get("freshness", {})
        ttl = fr.get("ttl_hours")
        return {
            "sha": sha, "observed_at": str(manifest["source"]["observed_at"]),
            "freshness": str(fr.get("status", "UNKNOWN")),
            "coverage": str(manifest.get("coverage_status", "UNKNOWN")),
            "ttl_hours": ttl if isinstance(ttl, int) and not isinstance(ttl, bool) and ttl > 0 else DEFAULT_TTL_HOURS,
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {"sha": "UNKNOWN", "observed_at": "UNKNOWN", "freshness": "UNKNOWN", "coverage": "UNKNOWN",
                "ttl_hours": DEFAULT_TTL_HOURS}


def _ts(value):
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def build_status(snapshot_dir, outcome, failure_class, now, reason="", observed_at=None):
    """outcome: OK | UNCHANGED | FAILED | HELD | CANCELLED | SKIPPED | IGNORED | anything else (-> UNKNOWN).

    CURRENT is reachable only when the run succeeded, the snapshot is FRESH with COMPLETE coverage,
    and the observation is within its TTL. Every other path yields STALE/HELD/UNKNOWN, so absence,
    failure, cancellation or a skipped run can never leave a CURRENT indicator.
    """
    last = read_last_valid(snapshot_dir)
    if failure_class not in FAILURE_CLASSES:
        failure_class = "UNKNOWN"
    obs = last["observed_at"]
    if outcome in ("OK", "UNCHANGED") and observed_at:
        obs = observed_at  # a fresh, confirmed observation (identical inputs) extends validity
    t_obs, t_now = _ts(obs), _ts(now)
    valid_until = (t_obs + timedelta(hours=last["ttl_hours"])).strftime("%Y-%m-%dT%H:%M:%SZ") if t_obs else "UNKNOWN"
    expired = not (t_obs and t_now) or t_now > t_obs + timedelta(hours=last["ttl_hours"])
    if last["sha"] == "UNKNOWN" or outcome not in KNOWN_OUTCOMES:
        state = "UNKNOWN"
    elif outcome in ("OK", "UNCHANGED"):
        if last["freshness"] != "FRESH" or last["coverage"] != "COMPLETE":
            state = "SNAPSHOT_" + (last["freshness"] if last["freshness"] != "FRESH" else "PARTIAL")
        elif expired:
            state = "STALE_TTL_EXPIRED"
        else:
            state = "CURRENT"
    elif outcome == "HELD":
        state = "HELD_LAST_VALID"
    else:
        state = "STALE_LAST_VALID"
    failing = outcome not in ("OK", "UNCHANGED")
    return {
        "schema": "observatory-status/2",
        "state": state,
        "last_valid_source_sha": last["sha"],
        "last_valid_observed_at": last["observed_at"],
        "valid_until": valid_until,
        "ttl_hours": last["ttl_hours"],
        "last_run_outcome": outcome if outcome in KNOWN_OUTCOMES else "UNKNOWN",
        "last_run_at": now,
        "failure_class": failure_class if failing else "NONE",
        "failure_reason": str(reason)[:200] if failing else "",
        "authority_effect": "NONE",
        "note": "Snapshot files are never modified by this indicator. A static image cannot expire itself: treat it as STALE after valid_until. UNKNOWN means no valid snapshot or an unrecognised run result.",
    }


def render_status_svg(status):
    bad = status["state"] != "CURRENT"
    if status["state"].startswith("STALE"):
        label = "STALE"
    elif status["state"].startswith("HELD"):
        label = "HELD"
    elif status["state"] == "CURRENT":
        label = "CURRENT"
    elif status["state"] == "UNKNOWN":
        label = "UNKNOWN"
    else:
        label = "LIMITED"
    if bad:
        shape = ('<polygon points="22,8 38,36 6,36" fill="#fff4d6" stroke="#8a5300" stroke-width="3"/>'
                 '<text x="22" y="33" text-anchor="middle" font-size="22" font-weight="700" fill="#5c3700">!</text>')
        fill, stroke, dash = "#fff8e6", "#8a5300", ' stroke-dasharray="8 4"'
    else:
        shape = ('<circle cx="22" cy="22" r="15" fill="#e3f4e8" stroke="#1b6b34" stroke-width="3"/>'
                 '<polyline points="14,23 20,29 31,15" fill="none" stroke="#1b6b34" stroke-width="4"/>')
        fill, stroke, dash = "#f1faf3", "#1b6b34", ""
    line1 = f"Observatory freshness: {label}"
    line2 = f"source {status['last_valid_source_sha'][:12]} observed {status['last_valid_observed_at']}; valid until {status['valid_until']}"
    if bad and status["failure_class"] != "NONE":
        line3 = f"failure class {status['failure_class']} - {status['failure_reason']}"
    elif bad:
        line3 = f"state {status['state']}; run {status['last_run_outcome']}; valid until {status['valid_until']}"
    else:
        line3 = f"valid until {status['valid_until']} (TTL {status['ttl_hours']}h); last run {status['last_run_outcome']} at {status['last_run_at']}"
    font = 'font-family="Arial, Helvetica, sans-serif"'
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 84" role="img" aria-labelledby="t d">'
        f'<title id="t">{clean(line1)}</title>'
        f'<desc id="d">{clean(line2)}; {clean(line3, 200)}. Authority effect NONE.</desc>'
        f'<rect x="1" y="1" width="758" height="82" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="2"{dash}/>'
        f'<g transform="translate(14,16)">{shape}</g>'
        f'<text x="68" y="30" {font} font-size="20" font-weight="700" fill="#1f2933">{clean(line1)}</text>'
        f'<text x="68" y="52" {font} font-size="14" fill="#1f2933">{clean(line2)}</text>'
        f'<text x="68" y="71" {font} font-size="14" fill="#1f2933">{clean(line3, 160)}</text>'
        "</svg>\n"
    )


def write_status(snapshot_dir, status_dir, outcome, failure_class, now, reason="", observed_at=None):
    status = build_status(snapshot_dir, outcome, failure_class, now, reason, observed_at)
    os.makedirs(status_dir, exist_ok=True)
    with open(os.path.join(status_dir, STATUS_JSON), "w", encoding="utf-8") as fh:
        json.dump(status, fh, indent=2, sort_keys=True)
        fh.write("\n")
    with open(os.path.join(status_dir, STATUS_SVG), "w", encoding="utf-8") as fh:
        fh.write(render_status_svg(status))
    return status


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--snapshot-dir", default="docs/observatory")
    ap.add_argument("--status-dir", required=True)
    ap.add_argument("--outcome", required=True, help="unrecognised values yield state UNKNOWN, never CURRENT")
    ap.add_argument("--failure-class", default="UNKNOWN")
    ap.add_argument("--reason", default="")
    ap.add_argument("--observed-at", help="observation time of a freshly confirmed snapshot")
    ap.add_argument("--now", required=True, help="UTC timestamp, e.g. 2026-12-06T22:00:00Z")
    args = ap.parse_args(argv)
    write_status(args.snapshot_dir, args.status_dir, args.outcome, args.failure_class, args.now, args.reason, args.observed_at)
    return 0


if __name__ == "__main__":
    sys.exit(main())
