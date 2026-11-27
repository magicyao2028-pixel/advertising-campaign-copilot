# Handoff

## Current state

- Published version: v1.1.1, published to `origin/main` on 2026-10-02 after independent review and explicit publication authorization: [commit `cbbf6e165e10b22a1148c4027504ab6a46bd1d6e`](https://github.com/magicyao2028-pixel/advertising-campaign-copilot/commit/cbbf6e165e10b22a1148c4027504ab6a46bd1d6e).
- Historical publication checks for that exact commit: [CI 36999074598](https://github.com/magicyao2028-pixel/advertising-campaign-copilot/actions/runs/36999074598) and [Pages 36999074695](https://github.com/magicyao2028-pixel/advertising-campaign-copilot/actions/runs/36999074695) both completed successfully. These are the original publication results, not a new test run for later documentation edits.
- Maintenance rounds completed: 10/10
- M4: governed creative-feedback replay, regression evidence, reviewer trial, and seven-claim evidence index
- M5: explicit minimum-sample checks for impressions, clicks and conversions; low-information cells are held for testing even when policy factors would otherwise qualify them for scale; eight-claim evidence index and trial regression.
- M6: deterministic priority-ordered experiment review queue for pause, hold-and-test and candidate-scale outcomes; the queue is advisory and performs no platform write.
- M7: bounded experiment-review export with action completion criteria; approvals remain unapplied and the export performs no platform write.
- M8: chronological, cell-linked synthetic review-history summary; reviewer outcomes remain advisory and perform no platform write.
- M9: accepted-only synthetic reviewer-feedback replay references current review events, excludes pending/rejected records and keeps approvals, campaign state and platform writes disabled.
- M10: accepted feedback is reconciled to current campaign reviews and stale deferred reviews are surfaced at an explicit analysis date; approvals, budget changes, campaign state and platform writes remain disabled.
- Runtime: offline Python 3.10+, no runtime dependencies
- Data: synthetic only
- External writes: none

## Reproduce

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m campaign_copilot.cli data/sample_campaign.json \
  --json-output examples/campaign_review.json \
  --markdown-output examples/campaign_review.md
python -m campaign_copilot.creative_feedback_cli
python -m campaign_copilot.trial_cli
```

## M4 evidence

- two accepted synthetic feedback records replay deterministically and remain blocked as expected;
- a pending auto-publish suggestion is visible but excluded from execution;
- replay uses an isolated campaign copy and never alters the source fixture;
- the trial validates external screening, feedback provenance, seven claims, and zero platform writes;
- synthetic labels are explicit and no adoption or commercial result is claimed.

## Preserved M3 evidence

- revenue uses ROAS plus a CPA guardrail under `OBJ-REV-001`;
- conversions use CPA plus a recorded-conversion gate under `OBJ-CONV-001`;
- leads require `qualified_lead` outcome semantics under `OBJ-LEAD-001`;
- each recommendation exposes factor weights, observed values, thresholds, pass/fail states, and total score;
- all existing period warnings, claim gates, human approval, and zero-write boundaries remain active.
- objective product claims require declared substantiation IDs;
- performance guarantees, absolute-safety claims and health outcomes are blocked with inspectable policy references;
- undeclared high-risk phrases are still caught by a narrow fallback scanner;
- policy references record publisher, URL and checked date, while explicitly avoiding a compliance guarantee.

## Maintenance status

The planned ten-round maintenance sequence is complete. Any later model, connector, persistence or live-data work requires a new evidence-backed contract and must preserve claim policies, provenance, period comparability, minimum-sample, approval and execution boundaries.

## Completion record

- each exported checklist has explicit completion criteria and is tested;
- low-information cells remain unable to qualify for scaling;
- old and new tests pass and the maintenance count advances only after publication is verified.
- review history is chronological, references exported cells, and records no applied approval or platform write.
- accepted feedback reconciles only to current review IDs and matching cell/action state;
- one stale deferred synthetic review is visible without changing budget, approval, campaign state or platform state;
- 78 offline tests and the deterministic M10 trial pass.

## P4 candidate history: Trial governance receipts

This section records the local candidate and recovery stages before the verified publication above. Test totals and review requirements below describe those historical stages.

- Reproduced on baseline `eb773dee08507b8dcee92e8b704c2e22d2c43ae0`: Trial still passed when review history reported one external action; the final writer also accepted boolean `false` in an integer write counter with cached PASS intact.
- Trial schema 1.1 retains baseline and creative-feedback receipts, checks exact boolean/integer values and nested recommendation/queue/export items, and lists invalid paths. The writer checks actual receipts again before saving; CLI FAIL exits with status 1.
- Package and module versions are aligned at 1.1.1 (the previous changelog already recorded 1.1.0 while package metadata still read 1.0.0).
- 85 offline tests, including final-writer receipt mutations, and a noneditable wheel-installed Trial pass locally. Reports are linked from the existing run claim in the evidence index.
- At the initial candidate stage, the ten-round maintenance count stayed 10/10; no remote CI or publication result was yet claimed.
- This validates synthetic returned receipts; it cannot prove real-world absence of platform actions, authenticate receipts, or certify policy compliance.

### P4-S1-R1 recovery history

DOT denied the original candidate because malformed required containers could raise during failure rendering and leave older PASS artifacts visible. The user authorized one additional attempt (original three plus one; four total). The recovered writer validates required container shapes, preserves invalid raw receipts, uses diagnostic-only Markdown for FAIL, and prepares/stages both outputs before replacement. At that recovery stage, package/module 1.1.1 and Trial schema 1.1 were unpublished candidates and independent DOT re-review was still required. The added regression covered pre-existing PASS across 91 container mutations, five nonobject report values and staged-pair publication; the full local suite reached 88 tests. The recovered candidate subsequently passed independent review and was published as recorded under [Current state](#current-state). Filesystem permission failures and process crashes remain outside the paired-output guarantee.
