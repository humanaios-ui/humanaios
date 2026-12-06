# HumanAIOS - Execution Observatory: Repository Systems Analysis (E0)

> Authority effect: **NONE**. This is an evidence projection, not an approval, release decision or deployment authorization.

## A. Identity and observation

- Repository: `humanaios-ui/humanaios` (public), default branch `main`
- **Observed source revision:** `dd957c040a138535e9973114d134a83e386410ac` (commit time 2026-12-03T07:33:05Z)
- Observation timestamp: 2026-12-06T22:02:01Z; generation timestamp: 2026-12-06T22:30:00Z; generation time: 3 ms
- **Freshness: FRESH** - observed SHA equals the default-branch head at observation time
- Event type for this run: `reconcile`; idempotency key `925a29288191093333c12ec9faaba660ca21ff9ebd03d596aa6ba1d63d3f50ba`
- Disposition: **HOLD - NOT READY FOR RELEASE OR ACCEPTANCE (observation only; no authority granted)**

Status semantics: GREEN = demonstrated/verified within scope; AMBER = incomplete/conditional; RED = observed failure/blocker; GRAY = UNKNOWN/not run/deferred; BLUE = informational/proposed. Every status is also written as text.

## B. Executive summary

| Indicator | Status | Detail |
|---|---|---|
| Hosted CI at exact head | RED (FAILED) | 1 verified, 3 failed, 2 unknown of 6 tracked workflows |
| Local tests (one environment) | RED (FAILED) | 9 passed (local, pytest, tests/test\_api\_bridge\_security.py); 6 passed, 5 failed (local, pytest, tests/test\_gates\_integration.py) |
| Open review threads | AMBER (INCOMPLETE) | 4 unresolved thread(s) on 4 of 21 open PR(s) |
| Verified human outcomes | GRAY (UNKNOWN) | UNKNOWN: no measured outcome record exists |
| Contradictions / HOLD / stale | AMBER (INCOMPLETE) | 2 conflicting, 3 on HOLD, 0 stale (all preserved, none hidden) |
| Truth ladder reached | RED (FAILED) | 0 of 8 levels fully verified; no level above Implemented is demonstrated |

No progress percentages are shown: none can be derived from the evidence.

## C. Development and research progression

| Date | Reference | Event | Claim status |
|---|---|---|---|
| 2026-08-08 | issue #57 | Brokerage phase-1 plan | BLUE |
| 2026-10-05 | PR #101 | System stance merged | BLUE (informational) |
| 2026-10-20 | PR #116 | Doc census merged | AMBER |
| 2026-10-27 | PR #123 | API bridge fail-closed | AMBER |
| 2026-10-27 | PR #124 | Witness pilot (non-main base) | AMBER |
| 2026-11-02 | PR #126 | Evaluator docs stubbed | BLUE (informational) |
| 2026-12-03 | PR #133 | Latest main commit (dep bump) | BLUE (informational) |

## D. Architecture and dependency map

| From | To | Relation | Basis |
|---|---|---|---|
| Intent / plan docs | NestJS API (agents, auth) | documented intent | **OBSERVED** |
| NestJS API (agents, auth) | Task service + queue | agent tasks | **PROPOSED** |
| Task service + queue | API bridge (fail-closed) | bridge ingestion | **PROPOSED** |
| API bridge (fail-closed) | Resource/readiness gates | gate checks | **PROPOSED** |
| NestJS API (agents, auth) | Supabase governance schema | persistence | **PROPOSED** |
| Task service + queue | Human worker model + matcher | needs human match | **PROPOSED** |
| Resource Miner (operations) | Human worker model + matcher | capability source | **PROPOSED** |
| On-Track Reflex / Witness (ops) | Verified human outcome | outcome witness | **PROPOSED** |
| Human worker model + matcher | Verified human outcome | delivery | **PROPOSED** |
| Supabase governance schema | On-Track Reflex / Witness (ops) | witness snapshots | **OBSERVED** |

OBSERVED edges are evidenced in the sources; PROPOSED edges are design intent only and are not wired.

Evidence chain (intention, requirements, resources, tasks, implementation, tests, findings, outcomes):

| Stage | Claims | Worst status |
|---|---|---|
| intention | 2 | BLUE |
| requirements | 3 | GRAY |
| resources | 8 | GRAY |
| tasks | 3 | GRAY |
| implementation | 5 | AMBER |
| tests | 9 | RED |
| findings | 6 | RED |
| outcomes | 7 | GRAY |

## E. Repository and CI status

| Claim | Status | Summary | Source (repo:ref @ revision) | Class | Uncertainty |
|---|---|---|---|---|---|
| document-control.yml push run at the observed head. | RED | 1 of 1 run(s) at exact head failed | humanaios-ui/humanaios:.github/workflows/document-control.yml @ `dd957c040a13` | OBSERVED\_REMOTE | Run named by file path indicates the workflow file did not load. |
| divergence-detect.yml push run at the observed head. | RED | 1 of 1 run(s) at exact head failed | humanaios-ui/humanaios:.github/workflows/divergence-detect.yml @ `dd957c040a13` | OBSERVED\_REMOTE | No scheduled run at this head; its daily schedule appears not to execute. |
| state-validate.yml push run at the observed head. | RED | 1 of 1 run(s) at exact head failed | humanaios-ui/humanaios:.github/workflows/state-validate.yml @ `dd957c040a13` | OBSERVED\_REMOTE | No scheduled run at this head. |
| Mesh-Sync-Batch scheduled runs at the observed head (workflow has a DRY\_RUN safety lock). | GREEN | 9 run(s) at exact head, all success | humanaios-ui/humanaios:.github/workflows/mesh-sync-batch.yml @ `dd957c040a13` | OBSERVED\_REMOTE | Scope: the dry-run dispatch job only. Does not test platform code. |
| API Bridge Sandbox Security Regression at the observed head. | GRAY | no run found at any head (UNKNOWN, not passing) | humanaios-ui/humanaios:.github/workflows/api-bridge-security-regression.yml @ `dd957c040a13` | NOT\_RUN | Workflow triggers only on pull\_request/workflow\_dispatch; no run exists for the main head. A pass on an old PR head would not count. |
| Synthetic Offline Witness Qualification at the observed head. | GRAY | no run found at any head (UNKNOWN, not passing) | humanaios-ui/humanaios:.github/workflows/offline-witness-sandbox.yml @ `dd957c040a13` | NOT\_RUN | Workflow is registered in GitHub but its file is absent from the main tree. |
| PR #124 (synthetic offline witness pilot) is MERGED. | AMBER HOLD | CONFLICT: merged into non-default base repair/api-bridge-fail-closed-20261022 | humanaios-ui/humanaios#124 @ `dd957c040a13` | OBSERVED\_REMOTE | Merged into base repair/api-bridge-fail-closed-20261022 (not main), about 18 s after PR #123 merged; tests/offline\_witness\_pilot is absent from main. Both facts preserved. |

## F. Measured progress and experimental results

| Claim | Status | Summary | Source (repo:ref @ revision) | Class | Uncertainty |
|---|---|---|---|---|---|
| README states HumanAIOS is an AI-human orchestration platform where workers complete real-world tasks delegated by AI agents, in pre-launch R&amp;D. | BLUE | path present at observed revision | humanaios-ui/humanaios:README.md @ `dd957c040a13` | DOCUMENTED | Statement of intent only; says nothing about implementation or outcomes. |
| Issue #57 (2026-08-08) planned Phase 1 Fair Research Task Brokerage: 20-50 real matches over 6 weeks, decision 2026-09-12. | BLUE | curated statement; not machine-checked | humanaios-ui/humanaios#57 @ `issue-open-o` | DOCUMENTED | Plan text. Issue has 0 comments; no evidence of any executed match. |
| agent/test\_\*.py local result. | GRAY | UNKNOWN: not measured | humanaios-ui/humanaios:agent/test\_task\_service.py @ `dd957c040a13` | NOT\_RUN | Not run (prometheus/opentelemetry dependencies not installed). UNKNOWN. |
| tests/test\_api\_bridge\_security.py run locally (synthetic, scope: that file only). | GREEN | 9 passed (local, pytest, tests/test\_api\_bridge\_security.py) | humanaios-ui/humanaios:tests/test\_api\_bridge\_security.py @ `dd957c040a13` | OBSERVED\_LOCAL | Local run by the observer with Flask 3/SQLAlchemy 2; not a hosted or independent run. |
| tests/test\_gates\_integration.py run locally. | RED | 6 passed, 5 failed (local, pytest, tests/test\_gates\_integration.py) | humanaios-ui/humanaios:tests/test\_gates\_integration.py @ `dd957c040a13` | OBSERVED\_LOCAL | Failures are test/code mismatches (NameError, missing ctor arg, one assertion); cause not independently reviewed. |
| Document-intelligence census README reports 976 tracked paths, 0 inspected, pinned to commit ebe164d. | AMBER HOLD | value 976 | humanaios-ui/humanaios:audits/document-intelligence/README.md @ `dd957c040a13` | DOCUMENTED | Pinned to an older revision (ebe164d); a different count is expected but is not reconciled in-repo. |
| git ls-tree at the observed revision lists tracked files. | AMBER HOLD | value 982 | humanaios-ui/humanaios:(git ls-tree) @ `dd957c040a13` | OBSERVED\_REMOTE | Includes compiled .pyc files. |
| Verified human outcomes (actual human benefit). | GRAY | UNKNOWN: not measured | humanaios-ui/humanaios:(none) @ `dd957c040a13` | NOT\_MEASURED | No outcome record exists in evidence. UNKNOWN. |
| Net resource benefit. | GRAY | UNKNOWN: not measured | humanaios-ui/humanaios:RESOURCE\_MEASUREMENT\_CONTRACT.md @ `dd957c040a13` | NOT\_MEASURED | Contract documents exist; no measured net value found. UNKNOWN. |

### Truth ladder

| Level | Status | Note |
|---|---|---|
| Implemented | AMBER | not demonstrated |
| Locally tested | RED | not demonstrated |
| Hosted CI tested | RED | not demonstrated |
| Independently verified | GRAY | not demonstrated |
| Human accepted | GRAY | not demonstrated |
| Authorized for deployment | GRAY | not demonstrated |
| Actual human benefit | GRAY | not demonstrated |
| Net resource benefit | GRAY | not demonstrated |

## G. Existing resources vs missing requirements

| Requirement | Existing resource | Resource status | Gap status | Gap detail |
|---|---|---|---|---|
| Intake human-deliverable tasks from agents | agent/task\_service.py (agent tasks only) | AMBER | AMBER | No human-worker, human-task, consent or workload table/entity was found in supabase/schema.sql or apps/api/src (only agent entities). |
| Know human capability / availability | none in repo; Resource Miner in operations | BLUE | AMBER | No human-worker, human-task, consent or workload table/entity was found in supabase/schema.sql or apps/api/src (only agent entities). |
| Match capability to requirement | none found | AMBER | AMBER | No capability-to-requirement matcher between human workers and tasks was found in this repository. |
| Safe, durable intake bridge | offline-integration/automation (PR #123) | AMBER | GRAY | API Bridge Sandbox Security Regression at the observed head. |
| Resource/readiness gating | src/gates | AMBER | RED | tests/test\_gates\_integration.py run locally. |
| Witness of delivered outcome | operations Witness/SCVC; pilot not on main | BLUE | AMBER HOLD | PR #124 (synthetic offline witness pilot) is MERGED. |
| Measure human workload &amp; utility | none found | GRAY | GRAY | Human-required workload and resource utility. |

Methods are labelled by what the repo implements: Resource Miner, On-Track Reflex, Witness and the existing observatory convention are *native in the `operations` repository, not in this repo*; Signal Router, Session Graph, Truth Maintenance and Resource Brokerage have no implementation here (proposed integration only).

## H. Open findings and corrective priorities

| Priority | Finding | Status | Evidence |
|---|---|---|---|
| 1 (F1) | 3 workflow files unparseable; push runs failed; their schedules do not execute. | RED | curated statement; not machine-checked |
| 2 (F2) | Local gates integration tests fail (see measure). | RED | 6 passed, 5 failed (local, pytest, tests/test\_gates\_integration.py) |
| 3 (F3) | Merged PR #124 content is not on main; workflow registered without file. | AMBER HOLD | CONFLICT: merged into non-default base repair/api-bridge-fail-closed-20261022 |
| 4 (F4) | Bridge audit INCONCLUSIVE; scope unconfirmed. | AMBER | curated statement; not machine-checked |
| 5 (F5) | No human worker/task/matching model found. | AMBER | curated statement; not machine-checked |
| 6 (F6) | Unresolved threads on dependency PRs. | AMBER | 4 unresolved thread(s) on 4 of 21 open PR(s) |
| 7 (F7) | Auth DI issue doc unreconciled (self-dated Feb 2026). | AMBER | path present at observed revision |
| 8 (F8) | Tracked-file count differs from census README (conflict preserved). | AMBER HOLD | value 982 |

## I. Human-required vs agent-actionable work

| Item | Actor | Status | Note |
|---|---|---|---|
| Repair 3 unparseable workflow files | AGENT\_ACTIONABLE | RED | human review and merge required |
| Reconcile 5 failing gate integration tests | AGENT\_ACTIONABLE | RED | human review required |
| Confirm audit scope for #122 | HUMAN\_REQUIRED | AMBER | owner decision |
| Decide fate of witness pilot not on main | HUMAN\_REQUIRED | AMBER | owner decision |
| Triage open dependency PRs / unresolved threads | AGENT\_ACTIONABLE | AMBER | human merge decision |
| Define human worker/task model | HUMAN\_REQUIRED | AMBER | product decision |
| Consented human task trial + outcome observation | HUMAN\_REQUIRED | GRAY | only a human can confirm benefit |
| Human workload and utility measurement | UNKNOWN | GRAY | split not established |

Human-required workload for service delivery: UNKNOWN (no task/worker model).

## J. Critical path to next verified outcome

- 1. Restore hosted CI signal (repair 3 workflow files) - current evidence: RED
- 2. Run security regression at the exact head - current evidence: GRAY
- 3. Settle #122 scope; independent review - current evidence: GRAY
- 4. Define human worker/task model and matcher - current evidence: AMBER
- 5. One consented human task, observed end to end - current evidence: GRAY
- 6. Record verified outcome, then reconsider next action - current evidence: GRAY

## Loop

Observe -> identify gap -> match resource -> perform work -> verify outcome -> update evidence -> reconsider next action -> (back to Observe).

Only the first two steps are performed by this tooling; matching, human work and outcome verification have no implemented path in this repo (UNKNOWN).

## Hook table (stale-claim events)

| Event | Existing event source | Claims affected (count) | Claim ids |
|---|---|---|---|
| `new_commit` | GitHub push event (existing Actions trigger) | 37 | census-doc, ci-bridge-sec, ci-diverg, ci-docctl, ci-meshsync, ci-stateval, ci-witness, count-tracked, gap-human-model, gap-match-engine, gap-router-graph-tm, indep-verif, intent-brokerage, intent-readme, issue-122, match-delivery, merged-124, outcome-human, outcome-net, req-phase1b, req-register-absent, res-acat, res-api, res-auth-issue, res-bridge, res-gates, res-intentos, res-schema, res-taskservice, res-telemetry, test-agent-local, test-bridge-local, test-gates-local, wf-invalid, xrepo-miner, xrepo-observatory, xrepo-reflex |
| `pr_head_changed` | GitHub pull\_request opened/synchronize/reopened (existing) | 9 | ci-bridge-sec, ci-diverg, ci-docctl, ci-meshsync, ci-stateval, ci-witness, merged-124, review-open, wf-invalid |
| `ci_completed` | GitHub workflow\_run completed (existing) | 7 | ci-bridge-sec, ci-diverg, ci-docctl, ci-meshsync, ci-stateval, ci-witness, wf-invalid |
| `review_finding` | GitHub pull\_request\_review / review\_comment (existing); thread resolution has no event | 1 | review-open |
| `issue_resolved` | GitHub issues opened/closed/reopened (existing) | 14 | gap-human-model, gap-match-engine, gap-router-graph-tm, indep-verif, intent-brokerage, issue-122, match-delivery, outcome-human, outcome-net, req-register-absent, wf-invalid, xrepo-miner, xrepo-observatory, xrepo-reflex |
| `authorization_changed` | No native event; changes arrive as commits to the authorization facts, or via dispatch | 3 | authz-automation, authz-deploy, authz-readme |
| `resource_availability_changed` | No native event; dispatch input or reconciliation only | 14 | gap-human-model, gap-match-engine, gap-router-graph-tm, indep-verif, intent-brokerage, issue-122, match-delivery, outcome-human, outcome-net, req-register-absent, wf-invalid, xrepo-miner, xrepo-observatory, xrepo-reflex |
| `experiment_result` | No native event; dispatch input or reconciliation only | 9 | human-accept, indep-verif, match-delivery, outcome-human, outcome-net, test-agent-local, test-bridge-local, test-gates-local, workload-human |
| `human_outcome_observed` | No native event; human-entered record via dispatch or reconciliation only | 9 | human-accept, indep-verif, match-delivery, outcome-human, outcome-net, test-agent-local, test-bridge-local, test-gates-local, workload-human |

Nothing is monitored by this document. See the update mechanism section.

## Recompute / reuse / HOLD

| Section | Claims | Recompute | Reuse (validated) | HOLD |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 43 | 40 | 0 | 3 |
| C | 5 | 3 | 0 | 2 |
| D | 12 | 12 | 0 | 0 |
| E | 7 | 6 | 0 | 1 |
| F | 9 | 7 | 0 | 2 |
| G | 16 | 15 | 0 | 1 |
| H | 8 | 6 | 0 | 2 |
| I | 9 | 8 | 0 | 1 |
| J | 6 | 6 | 0 | 0 |
| K | 19 | 19 | 0 | 0 |
| L | 0 | 0 | 0 | 0 |

Incremental vs full regeneration: rendering the whole dashboard is a single pass over about 40 claims and is cheaper than maintaining a cache. This design therefore regenerates everything and applies REUSE only to claim evidence whose input slice hash, source revision and dependencies are unchanged. HOLD marks unsupported or conflicting evidence, which is never promoted.

## K. Evidence limitations and overall disposition

Disposition: **HOLD - NOT READY FOR RELEASE OR ACCEPTANCE (observation only; no authority granted)**

Counts: GREEN 2, AMBER 16, RED 5, GRAY 14, BLUE 6; stale 0; HOLD 3; conflicting 2; withheld as restricted 0.

- Human usefulness: UNKNOWN (not measured). Independent verification: none recorded.
- Local test results come from one environment and are not hosted CI.
- Cross-repository facts are cited at their own revision and were not re-executed.
- Conflicts are preserved, e.g. census says 976 tracked paths vs 982 observed; PR #124 is MERGED but not on main.

## L. Primary recommendation

Restore the hosted CI signal (repair the three unparseable workflow files), reconcile the five failing local gate tests, then settle #122 audit scope before any readiness claim. This is a proposal; a human decides.

## Claim register

Every claim with its provenance. `verification` is the status text plus STALE/HOLD flags.

| Id | Chain | Status | Verification | Decision | Source | Revision | Observed | Depends on | Uncertainty |
|---|---|---|---|---|---|---|---|---|---|
| intent-readme | intention | BLUE | INFORMATIONAL\_UNVERIFIED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:README.md | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Statement of intent only; says nothing about implementation or outcomes. |
| intent-brokerage | intention | BLUE | INFORMATIONAL\_UNVERIFIED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios#57 | `issue-open-o` | 2026-12-06T22:02:01Z | - | Plan text. Issue has 0 comments; no evidence of any executed match. |
| req-register-absent | requirements | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:docs/ | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Path/title inspection only; not all tracked files were read. Absence is UNKNOWN, not zero. |
| req-phase1b | requirements | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:docs/PHASE\_1B\_ROADMAP.md | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Document self-dates to 2026-08-15; no completion evidence read. |
| res-api | implementation | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:apps/api/src/agents/agents.service.ts | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Code present; no hosted CI run, deployment, or runtime evidence. Agent records only; no human-worker entity. |
| res-taskservice | tasks | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:agent/task\_service.py | `dd957c040a13` | 2026-12-06T22:02:01Z | - | TaskWorker is a software thread worker, not a human. Not run here; its dependencies were not installed. |
| test-agent-local | tests | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:agent/test\_task\_service.py | `dd957c040a13` | 2026-12-06T22:02:01Z | res-taskservice | Not run (prometheus/opentelemetry dependencies not installed). UNKNOWN. |
| res-bridge | implementation | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios#123 | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Merged is not verified. PR text itself states no live deployment or audit certification is claimed. |
| test-bridge-local | tests | GREEN | VERIFIED\_IN\_SCOPE | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:tests/test\_api\_bridge\_security.py | `dd957c040a13` | 2026-12-06T22:02:01Z | res-bridge | Local run by the observer with Flask 3/SQLAlchemy 2; not a hosted or independent run. |
| test-gates-local | tests | RED | FAILED\_OBSERVED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:tests/test\_gates\_integration.py | `dd957c040a13` | 2026-12-06T22:02:01Z | res-gates | Failures are test/code mismatches (NameError, missing ctor arg, one assertion); cause not independently reviewed. |
| res-gates | implementation | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:src/gates/resource\_guard.py | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Whether it is wired into any task flow is not established. |
| res-auth-issue | findings | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:KNOWN\_ISSUES.md | `dd957c040a13` | 2026-12-06T22:02:01Z | - | No later status found. Unreconciled with the current apps/api and src/auth-system code; may be resolved or stale. |
| res-schema | resources | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:supabase/schema.sql | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Deployment of this schema is not evidenced. |
| gap-human-model | requirements | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:supabase/schema.sql | `dd957c040a13` | 2026-12-06T22:02:01Z | res-schema, res-api | Other schemas/branches were not searched; may exist outside the inspected files. |
| res-telemetry | implementation | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:telemetry-platform/ | `dd957c040a13` | 2026-12-06T22:02:01Z | - | No runtime or deployment evidence. Dependency bump PRs unreviewed. |
| res-acat | resources | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:tools/acat\_observability\_bridge.py | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Not run; research outcomes not read. |
| res-intentos | resources | BLUE | INFORMATIONAL\_UNVERIFIED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:intent-os-universal-v2.html | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Integration with this platform not established. |
| xrepo-miner | resources | BLUE | INFORMATIONAL\_UNVERIFIED | RECOMPUTE | humanaios-ui/operations: humanaios-ui/operations:humanaios-funding-pipeline/resource-miner | `cb46954c7b43` | 2026-12-06T22:02:01Z | - | Tree listing only; operations code was not executed. Whether it matches human capability to platform tasks is UNKNOWN. |
| xrepo-reflex | resources | BLUE | INFORMATIONAL\_UNVERIFIED | RECOMPUTE | humanaios-ui/operations: humanaios-ui/operations:.github/workflows/on-track-reflex-observe.yml | `cb46954c7b43` | 2026-12-06T22:02:01Z | - | Read-only inspection; patterns are reused as design references only, not wired in. |
| xrepo-observatory | resources | BLUE | INFORMATIONAL\_UNVERIFIED | RECOMPUTE | humanaios-ui/operations: humanaios-ui/operations:docs/OPERATIONS\_OBSERVATORY\_E0.md | `cb46954c7b43` | 2026-12-06T22:02:01Z | - | Its draft/admission state was not verified here. |
| gap-router-graph-tm | resources | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:(tree-wide content search) | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Docs naming these concepts elsewhere would not be found by this search. Do not assume integration. |
| gap-match-engine | resources | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:agent/ apps/api/src | `dd957c040a13` | 2026-12-06T22:02:01Z | gap-human-model | Searched agent/, apps/api/src for match/skill/capability; other code not read. |
| census-doc | findings | AMBER | PARTIAL\_OR\_CONDITIONAL;HOLD | HOLD | humanaios-ui/humanaios: humanaios-ui/humanaios:audits/document-intelligence/README.md | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Pinned to an older revision (ebe164d); a different count is expected but is not reconciled in-repo. |
| count-tracked | findings | AMBER | PARTIAL\_OR\_CONDITIONAL;HOLD | HOLD | humanaios-ui/humanaios: humanaios-ui/humanaios:(git ls-tree) | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Includes compiled .pyc files. |
| ci-docctl | tests | RED | FAILED\_OBSERVED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/document-control.yml | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Run named by file path indicates the workflow file did not load. |
| ci-diverg | tests | RED | FAILED\_OBSERVED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/divergence-detect.yml | `dd957c040a13` | 2026-12-06T22:02:01Z | - | No scheduled run at this head; its daily schedule appears not to execute. |
| ci-stateval | tests | RED | FAILED\_OBSERVED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/state-validate.yml | `dd957c040a13` | 2026-12-06T22:02:01Z | - | No scheduled run at this head. |
| ci-meshsync | tests | GREEN | VERIFIED\_IN\_SCOPE | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/mesh-sync-batch.yml | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Scope: the dry-run dispatch job only. Does not test platform code. |
| ci-bridge-sec | tests | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/api-bridge-security-regression.yml | `dd957c040a13` | 2026-12-06T22:02:01Z | res-bridge | Workflow triggers only on pull\_request/workflow\_dispatch; no run exists for the main head. A pass on an old PR head would not count. |
| ci-witness | tests | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/offline-witness-sandbox.yml | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Workflow is registered in GitHub but its file is absent from the main tree. |
| merged-124 | implementation | AMBER | PARTIAL\_OR\_CONDITIONAL;HOLD | HOLD | humanaios-ui/humanaios: humanaios-ui/humanaios#124 | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Merged into base repair/api-bridge-fail-closed-20261022 (not main), about 18 s after PR #123 merged; tests/offline\_witness\_pilot is absent from main. Both facts preserved. |
| review-open | findings | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:open PRs | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Threads observed on dependency-bump PRs only; first 100 threads per PR read. |
| issue-122 | findings | AMBER | PARTIAL\_OR\_CONDITIONAL | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios#122 | `issue-open-o` | 2026-12-06T22:02:01Z | - | Canonical spec lives in humanaios-ui/operations#974 (not read in full). |
| wf-invalid | findings | RED | FAILED\_OBSERVED | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/ | `dd957c040a13` | 2026-12-06T22:02:01Z | ci-docctl, ci-diverg, ci-stateval | Embedded heredoc/script text at column 0 is the apparent cause; fix not attempted. |
| match-delivery | tasks | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios#57 | `dd957c040a13` | 2026-12-06T22:02:01Z | gap-match-engine | No record found in evidence. UNKNOWN, not zero. |
| workload-human | tasks | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:(none) | `dd957c040a13` | 2026-12-06T22:02:01Z | - | No workload instrumentation found. UNKNOWN. |
| indep-verif | outcomes | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios#122 | `dd957c040a13` | 2026-12-06T22:02:01Z | issue-122 | Issue #122 is INCONCLUSIVE; no independent PASS recorded. |
| human-accept | outcomes | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:(none) | `dd957c040a13` | 2026-12-06T22:02:01Z | - | No acceptance record observed. UNKNOWN. |
| authz-deploy | outcomes | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:(none) | `dd957c040a13` | 2026-12-06T22:02:01Z | - | No grant observed. A visualization is not an authorization. |
| authz-readme | outcomes | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:README.md | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Not requested or granted. README untouched. |
| authz-automation | outcomes | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:.github/workflows/observatory-update.yml | `dd957c040a13` | 2026-12-06T22:02:01Z | - | Workflow ships disabled; enabling is a human decision. |
| outcome-human | outcomes | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:(none) | `dd957c040a13` | 2026-12-06T22:02:01Z | match-delivery, human-accept | No outcome record exists in evidence. UNKNOWN. |
| outcome-net | outcomes | GRAY | UNKNOWN\_OR\_NOT\_RUN | RECOMPUTE | humanaios-ui/humanaios: humanaios-ui/humanaios:RESOURCE\_MEASUREMENT\_CONTRACT.md | `dd957c040a13` | 2026-12-06T22:02:01Z | outcome-human | Contract documents exist; no measured net value found. UNKNOWN. |

## Update mechanism (proposal; disabled by default)

See `docs/observatory/README.md` for commands, guards and the exact authorization steps. Summary:

- **Determination:** the repository has no Signal Router, Session Graph, Truth Maintenance or event bus; `operations` has an On-Track Reflex observer and a graph-freshness workflow, but they are scoped to that repository. GitHub Actions events already cover the needed triggers (push, pull_request, workflow_run, issues, review), so no new event system, database or monitoring service is added. Events with no native source (authorization change, resource availability, experiment result, human outcome) arrive via manual dispatch or periodic reconciliation.
- `.github/workflows/observatory-update.yml` ships INACTIVE: jobs require repository variable `OBSERVATORY_ENABLED == 'true'` (unset), manual dispatch is dry-run only, `schedule:` is commented out, and publish/commit-back is a commented block.
- Guards: own-output `paths-ignore`, bot-actor and skip-marker checks, concurrency group with cancel-in-progress, idempotency key (source SHA + input hash), unchanged-content no-commit check excluding timestamps, exact-head CI validity.
- Failure handling: the last valid snapshot is left untouched; `observatory-status.json` and `observatory-status.svg` are written by a separate step that does not depend on the generator, showing last valid SHA, time, failure class and a text/shape STALE marker.

### Proposed README snippet (NOT applied; README unchanged)

```markdown
![HumanAIOS Execution Observatory](docs/observatory/humanaios-execution-observatory.svg)
![Observatory freshness](docs/observatory/observatory-status.svg)
```

Public/private boundary: the SVG is generated only from public-repository facts; a human must review before it is shown in the public README.

## Measurements

| Measure | Value |
|---|---|
| Source records inspected (CI runs / open PRs / open issues / workflows / cited paths) | 23 / 21 / 11 / 11 / 11 |
| Tracked paths listed (not individually read) | 982 |
| Claims total / machine-checked kinds | 43 |
| Stale claims detected in this run | 0 |
| Contradictions preserved (conflict groups + merge-base conflicts) | 3 |
| Claims independently verified | UNKNOWN (no independent review record) |
| Generation time (this run) | @@GENERATION\_MS@@ ms |
| Human usefulness | UNKNOWN (not measured) |
| Dependencies introduced | none beyond Python 3 stdlib (PyYAML optional for one test) |
| Authoring: actionlint | v1.7.7 reported no findings on observatory-update.yml |
| Authoring: claim\_evaluation\_ms\_median\_of\_20 | 0.1 |
| Authoring: existing\_repo\_tests | unchanged; not modified by this work |
| Authoring: full\_regeneration\_ms\_median\_of\_20 | 3.0 |
| Authoring: human\_review\_burden | 6 code/doc files plus 1 workflow plus 3 data/generated outputs; about 2,400 lines of code, tests, workflow and docs to review (wc -l); decisions needed: 1 (enable) plus optional schedule/publish/README |
| Authoring: mutation\_checks | 5 of 5 deliberate generator mutations (CI head check, own-output guard, CI failure, stale demotion after test strengthening, first attempt not discriminating) were caught; 1 initial test was too weak and was strengthened |
| Authoring: render\_ms\_median\_of\_20 | 2.0 |
| Authoring: selective\_vs\_full | selective evaluation saves about 0.1 ms of 3.0 ms; full deterministic regeneration chosen, no cache built |
| Authoring: stale\_detection\_fixtures | 6 of 6 stale/freshness fixtures classified as expected (head mismatch, outdated revision, own-output advance, missing head info, CI sha mismatch, no CI) |
| Authoring: test\_suite | 51 tests in tests/test\_observatory\_e0.py, 51 passed, 0 failed (python3 -m unittest, one local run) |

