# HumanAIOS Execution Observatory (E0)

Authority effect: **NONE**. This directory holds an evidence-grounded projection of the repository's actual state. A graphic is not authority: it does not approve a release, deployment, README change or automation.

## Files

| Path | Role |
|---|---|
| `humanaios-execution-observatory.svg` | Stable path for the latest approved snapshot (candidate README graphic) |
| `SYSTEMS_ANALYSIS_REPORT.md` | Accessible text report (sections A-L, graph, loop, hook table, claim register, measurements) |
| `evidence-manifest.json` | Machine-readable claims bound to the **observed** source SHA (not the commit that stores it) |
| `observatory-status.json` / `.svg` | Independent freshness indicator written by `tools/observatory_status.py`; shows last valid SHA/time and failure class |
| `facts.json` | Collected evidence (output of `tools/observatory_e0_collect.py`) plus human-maintained `authorizations` and `measures` |
| `claims.json` | Curated claim catalog: statuses are computed from facts; `ceiling` caps a claim, never raises it |

Code: `tools/observatory_e0.py` (generator + pipeline), `tools/observatory_e0_render.py` (SVG/Markdown), `tools/observatory_e0_collect.py` (read-only collector), `tools/observatory_status.py` (TTL-aware indicator), `tools/observatory_boundary.py` (allowlist projection + class-code scan), `tools/observatory_ci.py` (workflow event/outcome mapping), `tools/observatory_local_runner.py` (local workflow simulation). Tests: `tests/test_observatory_e0.py`, `tests/test_observatory_integrity.py`. Workflow: `.github/workflows/observatory-update.yml` (**disabled**).

## Reproduce

```bash
# 1. Collect facts (read-only gh/git calls; needs gh auth with read access). Optional: facts.json is committed.
python3 tools/observatory_e0_collect.py --repo humanaios-ui/humanaios --out docs/observatory/facts.json
# 2. Dry-run generation into a staging directory (nothing under docs/observatory is touched)
python3 tools/observatory_e0.py --work-dir ../observatory-stage --now 2026-12-06T22:30:00Z --generation-ms 0
# 3. Tests (stdlib only; PyYAML optional for one workflow-parse test)
python3 -m unittest tests.test_observatory_e0 tests.test_observatory_integrity -v
# 4. Lint the workflow (actionlint v1.7.7 used for the committed result)
actionlint .github/workflows/observatory-update.yml
```

Publishing into `docs/observatory/` is refused unless both `--mode publish` and `OBSERVATORY_PUBLISH_ENABLED=true` are set. Same inputs, same `--now` and `--generation-ms` give byte-identical output. Visual check only: render the SVG with a headless browser; no PNG is committed.

## Update mechanism (proposal; disabled by default)

Determination: no Signal Router, Session Graph, Truth Maintenance, event bus or database exists in this repository. `humanaios-ui/operations` has an On-Track Reflex observer and a graph-freshness workflow, but they target that repository. GitHub Actions events already cover the needed triggers, so no new event system, database or monitoring service is added.

Pipeline (`run_update`): validate event (malformed means HOLD) -> own-output guard -> idempotency check (source SHA + input hash) -> identify affected claims and transitive dependents -> RECOMPUTE / validated REUSE / HOLD per claim -> independent validation (no GREEN with stale, hold, conflict, unknown or failed dependency; CI valid only when `head_sha` equals the observed SHA; visibility must be public) -> regenerate SVG, report and manifest into a staging directory -> content-hash comparison (timestamps excluded) -> publish only if explicitly enabled and changed. Any failure leaves the last valid snapshot byte-identical and updates only the status indicator.

Events with no native GitHub source (authorization change, resource availability, experiment result, human outcome) are covered by `workflow_dispatch` input or periodic reconciliation, not by a new listener.

Guards: `paths-ignore` for own outputs (a test asserts it equals `OWN_OUTPUT_PATHS`); bot-actor and `[skip ci]` checks; per-PR/ref concurrency with `cancel-in-progress`; idempotency key; no-commit on unchanged content; GITHUB_TOKEN pushes do not trigger workflows (defense in depth, not relied on).

## Observation integrity

- Four revisions are kept apart everywhere: observed source revision, collector revision (trusted code that ran), generated output revision (never self-referenced; `UNASSIGNED_AT_GENERATION`), current repository head (re-read at the end of collection).
- Every collection is bounded by an explicit cap and reports `total_available / inspected / omitted / inaccessible`. Any omission or inaccessibility, or a head that moved during collection, makes the snapshot PARTIAL and STALE; affected claims are capped at AMBER.
- Check runs are judged by their own `head_sha`; a mismatch with the observed SHA is STALE/UNKNOWN, never green. Unresolved current and unresolved outdated review threads are counted separately.
- Freshness binds to coverage, observation time and a 24 h TTL, not only the SHA. The status indicator is computed so that failure, cancellation, skipped runs, absence or an unrecognised result can never yield CURRENT.
- Public boundary: facts are projected through an allowlist (`observatory_boundary.py`); any dropped field or scan hit (email, token, local path, non-allowlisted URL/repo) aborts publication with a class code only.

Committed coverage at the observed revision: ci_runs 24/24, open_prs 22/22, review_threads 4/4, pr_check_runs 50/50, observed_head_check_runs 25/25, merged_prs 86/86, open_issues 11/11 (omitted 0, inaccessible 0).

## Candidate-branch testing

A GitHub `workflow_dispatch` run needs the workflow file on the default branch, so the complete workflow cannot be run on GitHub before merge. Substitute: `python3 tools/observatory_local_runner.py --help` simulates the gated steps (dry-run only, fault injection for failure/cancelled/skipped) and the tests exercise it. Runner overhead on hosted runners is UNKNOWN.

## Human steps to enable (NOT performed)

Three independent gates; setting one never enables another.

1. Dry-run: set variable `OBSERVATORY_DRYRUN_ENABLED=true`, then run the workflow manually (`workflow_dispatch`). Artifacts only.
2. Event-driven refresh: set variable `OBSERVATORY_EVENTS_ENABLED=true`. Still dry-run artifacts only.
3. Publication: in a reviewed PR uncomment the publish job, create environment `observatory-publish` with required reviewers, grant `contents: write` to that job only, set `OBSERVATORY_PUBLISH_ENABLED=true`, and complete the public/private boundary review.
4. Periodic reconciliation (optional): uncomment `schedule:` in a reviewed PR (requires explicit authorization).
5. README display (optional): separate reviewed change with the snippet below.

```markdown
![HumanAIOS Execution Observatory](docs/observatory/humanaios-execution-observatory.svg)
![Observatory freshness](docs/observatory/observatory-status.svg)
```

To disable again, unset the variables above.

## Boundaries

- Public-safe only: restricted evidence is excluded; claims flagged `restricted` are counted, never rendered.
- Missing is UNKNOWN, never zero, complete or accepted. Merged PR is not a verified human outcome; a passing test is not release acceptance.
- The committed snapshot binds to observed SHA `dd957c040a138535e9973114d134a83e386410ac`; the commit storing it is intentionally not referenced.
