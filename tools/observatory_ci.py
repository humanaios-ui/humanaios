#!/usr/bin/env python3
"""Glue shared by the observatory workflow and the local runner. Authority effect: NONE.

Keeps the workflow YAML free of logic so the mapping is testable:
  event    - build the event payload from environment variables (never from inline expressions)
  outcome  - map (job result, generator outcome) to a status-indicator outcome
  status   - write the independent status indicator for that mapping
Stdlib only.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import observatory_status  # noqa: E402

GEN_TO_STATUS = {"CHANGED": "OK", "OK": "OK", "UNCHANGED": "UNCHANGED", "NOOP": "UNCHANGED", "FAILED": "FAILED",
                 "HELD": "HELD", "IGNORED": "IGNORED"}


def build_event(env):
    name = env.get("EVENT_NAME", "")
    if name == "workflow_dispatch" and env.get("DISPATCH_TYPE", "reconcile") != "reconcile":
        name = env["DISPATCH_TYPE"]
    return {"event_name": name, "action": env.get("EVENT_ACTION", ""), "actor": env.get("EVENT_ACTOR", ""),
            "message": env.get("EVENT_MESSAGE", ""), "workflow_name": env.get("EVENT_WORKFLOW", "")}


def map_outcome(job_result, gen_outcome="", gen_class=""):
    """Absence, failure, cancellation or an unrecognised value can never map to a success outcome."""
    if job_result == "success":
        out = GEN_TO_STATUS.get(gen_outcome)
        if out is None:
            return "UNKNOWN", "UNKNOWN"
        return out, (gen_class or "UNKNOWN") if out in ("FAILED", "HELD") else "NONE"
    if job_result == "failure":
        return "FAILED", "GENERATION_ERROR"
    if job_result == "cancelled":
        return "CANCELLED", "UNKNOWN"
    if job_result == "skipped":
        return "SKIPPED", "UNKNOWN"
    return "UNKNOWN", "UNKNOWN"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("event")
    e.add_argument("--out", required=True)
    o = sub.add_parser("outcome")
    o.add_argument("--result", default="")
    o.add_argument("--gen-outcome", default="")
    o.add_argument("--gen-class", default="")
    s = sub.add_parser("status")
    s.add_argument("--result", default="")
    s.add_argument("--gen-outcome", default="")
    s.add_argument("--gen-class", default="")
    s.add_argument("--snapshot-dir", default="docs/observatory")
    s.add_argument("--status-dir", required=True)
    s.add_argument("--now", required=True)
    s.add_argument("--observed-at")
    a = ap.parse_args(argv)
    if a.cmd == "event":
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(build_event(os.environ), fh)
        return 0
    outcome, cls = map_outcome(a.result, a.gen_outcome, a.gen_class)
    if a.cmd == "outcome":
        print(f"outcome={outcome}\nfailure_class={cls}")
        return 0
    observatory_status.write_status(a.snapshot_dir, a.status_dir, outcome, cls, a.now, cls if cls != "NONE" else "",
                                    a.observed_at)
    return 0


if __name__ == "__main__":
    sys.exit(main())
