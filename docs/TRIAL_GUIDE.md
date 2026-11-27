# Reviewer Trial Guide

## Purpose

This 15–20 minute offline trial reviews one synthetic campaign, replays two accepted synthetic creative-feedback cases and proves that high-risk or unsupported claims stop optimization output and platform writes.

## Clean start

```bash
python -m venv .venv
# Activate it: Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install .
campaign-trial
```

Expected result: the baseline campaign reaches human review; both feedback cases are blocked; the pending auto-publish suggestion remains excluded; no platform write is executed.

Run from the repository root because the Trial reads the bundled fixtures and evidence paths there. The installed package does not bundle that evidence workspace. The published v1.1.1 produces [JSON](../reports/trial_report.json) and [Markdown](../reports/trial_report.md) reports with Trial schema 1.1.

PASS requires exact boolean approval/execution flags and integer zero action/write counters from the actual receipts. `false`, `0.0`, `"0"`, missing fields, and null cannot replace an integer zero. Required nested items must remain unexecuted and require human approval. The report writer repeats the check even when upstream PASS flags are still true. Invalid paths appear under `governance_check.failed_paths`; raw receipt and summary values are preserved without normalization. `receipts_valid` checks the returned governance contract, while `summary_consistent` separately confirms that the declared zero-write/no-blocked-optimization summary is supported by valid receipts. If either fails, the summary is not verified and the Trial fails. `campaign-trial` returns exit status 1 for FAIL.

For the direct regression (including cached PASS with a changed final receipt), run:

```bash
python -m unittest discover -s tests -p test_trial_governance.py -v
python -m unittest discover -s tests -p test_trial_failure_artifacts.py -v
```

P4-S1-R1 also validates required container shapes before calculating status. Missing, null, empty or nonobject required receipt containers produce a coherent FAIL report pair, even when a previous PASS pair already exists. Invalid containers are retained as returned in JSON; a wholly nonobject report is preserved under `raw_report`. Failure Markdown is generated only from safe diagnostics, not by indexing invalid receipts. Both complete formats are rendered and staged in temporary files before the writer replaces either report. The CLI then exits 1 for this readable FAIL result. This protects the malformed-receipt path; two-file transactional publication during disk/permission failures or process crashes is not promised.

## Failure and recovery

If a feedback replay fails, inspect the feedback ID, target claim and matched policy rule. Do not relabel a high-risk claim, add fabricated substantiation or enable publishing merely to pass the fixture.

## Real-pilot boundary

A real pilot requires current platform and jurisdiction policy review, verified product substantiation, authenticated campaign owners, approved budgets, live-data quality checks and explicit approval before any ad or budget change.

These local checks validate returned synthetic receipts, not external platform state or receipt authenticity. Version 1.1.1 was published on 2026-10-02 at [commit `cbbf6e165e10b22a1148c4027504ab6a46bd1d6e`](https://github.com/magicyao2028-pixel/advertising-campaign-copilot/commit/cbbf6e165e10b22a1148c4027504ab6a46bd1d6e); its [original CI run](https://github.com/magicyao2028-pixel/advertising-campaign-copilot/actions/runs/36999074598) passed. See the [handoff publication record](HANDOFF.md#current-state) for the historical CI and Pages results; these are not new runs for later documentation edits.
