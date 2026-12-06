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
from xml.sax.saxutils import escape

STATUS_JSON = "observatory-status.json"
STATUS_SVG = "observatory-status.svg"
MANIFEST = "evidence-manifest.json"
FAILURE_CLASSES = (
    "NONE", "GENERATION_ERROR", "VALIDATION_ERROR", "BOUNDARY_ERROR", "COLLECTION_ERROR",
    "MALFORMED_EVENT", "UNKNOWN",
)
_BAD_XML = re.compile("[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd]")
_SHA = re.compile(r"^[0-9a-f]{40}$")


def clean(value, limit=120):
    text = _BAD_XML.sub("", str(value))[:limit]
    return escape(text, {'"': "&quot;"})


def read_last_valid(snapshot_dir):
    """Return (sha, observed_at, freshness) of the last published manifest, UNKNOWN when unreadable."""
    path = os.path.join(snapshot_dir, MANIFEST)
    try:
        with open(path, encoding="utf-8") as fh:
            manifest = json.load(fh)
        sha = manifest["source"]["observed_sha"]
        if not isinstance(sha, str) or not _SHA.match(sha):
            raise ValueError("bad sha")
        return sha, str(manifest["source"]["observed_at"]), str(manifest.get("freshness", {}).get("status", "UNKNOWN"))
    except (OSError, ValueError, KeyError, TypeError):
        return "UNKNOWN", "UNKNOWN", "UNKNOWN"


def build_status(snapshot_dir, outcome, failure_class, now, reason=""):
    """outcome: OK | UNCHANGED | FAILED | HELD."""
    sha, observed_at, snap_fresh = read_last_valid(snapshot_dir)
    if failure_class not in FAILURE_CLASSES:
        failure_class = "UNKNOWN"
    if outcome in ("OK", "UNCHANGED"):
        state = "CURRENT" if snap_fresh == "FRESH" else "SNAPSHOT_" + snap_fresh
    elif outcome == "HELD":
        state = "HELD_LAST_VALID"
    else:
        state = "STALE_LAST_VALID"
    return {
        "schema": "observatory-status/1",
        "state": state,
        "last_valid_source_sha": sha,
        "last_valid_observed_at": observed_at,
        "last_run_outcome": outcome,
        "last_run_at": now,
        "failure_class": failure_class if outcome in ("FAILED", "HELD") else "NONE",
        "failure_reason": str(reason)[:200] if outcome in ("FAILED", "HELD") else "",
        "authority_effect": "NONE",
        "note": "Snapshot files are never modified by this indicator. UNKNOWN means the last manifest could not be read.",
    }


def render_status_svg(status):
    bad = status["state"] != "CURRENT"
    if status["state"].startswith("STALE"):
        label = "STALE"
    elif status["state"].startswith("HELD"):
        label = "HELD"
    elif status["state"] == "CURRENT":
        label = "CURRENT"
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
    line2 = f"last valid source {status['last_valid_source_sha'][:12]} observed {status['last_valid_observed_at']}"
    if bad and status["failure_class"] != "NONE":
        line3 = f"failure class {status['failure_class']} - {status['failure_reason']}"
    else:
        line3 = f"last run {status['last_run_outcome']} at {status['last_run_at']}"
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


def write_status(snapshot_dir, status_dir, outcome, failure_class, now, reason=""):
    status = build_status(snapshot_dir, outcome, failure_class, now, reason)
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
    ap.add_argument("--outcome", choices=["OK", "UNCHANGED", "FAILED", "HELD"], required=True)
    ap.add_argument("--failure-class", default="UNKNOWN")
    ap.add_argument("--reason", default="")
    ap.add_argument("--now", required=True, help="UTC timestamp, e.g. 2026-12-06T22:00:00Z")
    args = ap.parse_args(argv)
    write_status(args.snapshot_dir, args.status_dir, args.outcome, args.failure_class, args.now, args.reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
