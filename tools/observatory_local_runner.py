#!/usr/bin/env python3
"""Local simulation of .github/workflows/observatory-update.yml (candidate-branch testing aid).

Authority effect: NONE. Runs the same steps the workflow runs, with the same modules, in a scratch
directory: gate check -> event payload -> dry-run generation -> status indicator. It never publishes,
never writes inside the snapshot directory, sets no repository variables and does not contact GitHub
(collection is a separate command: tools/observatory_e0_collect.py).

It cannot prove runner behaviour (permissions, checkout, artifact upload, concurrency); those remain
UNKNOWN until a real workflow_dispatch dry-run, which GitHub allows only once the workflow file exists
on the default branch. Stdlib only.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import observatory_ci  # noqa: E402
import observatory_e0  # noqa: E402
from observatory_status import write_status  # noqa: E402


def gate_open(event_name, variables):
    """Mirror of the workflow job `if:` gate. Each level reads only its own variable."""
    if event_name == "workflow_dispatch":
        return variables.get("OBSERVATORY_DRYRUN_ENABLED") == "true"
    return variables.get("OBSERVATORY_EVENTS_ENABLED") == "true"


def simulate(facts, claims, snapshot_dir, out_dir, env, variables, now, job_result=None):
    """Run the refresh+status jobs. job_result forces cancelled/skipped/failure for fault injection."""
    steps = {"gate": gate_open(env.get("EVENT_NAME", ""), variables)}
    gen = {}
    if not steps["gate"]:
        refresh = "skipped"
    else:
        os.makedirs(out_dir, exist_ok=True)
        event = observatory_ci.build_event(env)
        t0 = time.perf_counter()
        gen = observatory_e0.run_update(facts, claims, snapshot_dir, out_dir, event, now, "dry-run")
        steps["generation_seconds"] = round(time.perf_counter() - t0, 4)
        refresh = "success"
    result = job_result or refresh
    outcome, cls = observatory_ci.map_outcome(result, gen.get("outcome", ""), gen.get("failure_class", ""))
    status = write_status(snapshot_dir, os.path.join(out_dir, "status"), outcome, cls, now, cls if cls != "NONE" else "")
    steps.update(refresh_result=result, mapped_outcome=outcome, generator=gen, status_state=status["state"],
                 published=bool(gen.get("published")))
    return steps


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--facts", default="docs/observatory/facts.json")
    ap.add_argument("--claims", default="docs/observatory/claims.json")
    ap.add_argument("--snapshot-dir", default="docs/observatory")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--event-name", default="workflow_dispatch")
    ap.add_argument("--set-var", action="append", default=[], help="NAME=value; simulates a repository variable")
    ap.add_argument("--job-result", choices=["success", "failure", "cancelled", "skipped"])
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    variables = dict(v.split("=", 1) for v in a.set_var)
    now = a.now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    res = simulate(a.facts, a.claims, a.snapshot_dir, a.out_dir, {"EVENT_NAME": a.event_name}, variables, now, a.job_result)
    print(json.dumps(res, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
