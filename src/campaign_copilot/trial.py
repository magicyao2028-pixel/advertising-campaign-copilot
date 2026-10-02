from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from .copilot import CampaignCopilot
from .creative_feedback import replay_creative_feedback
from .experiment_queue import build_experiment_queue
from .review_export import build_experiment_review_export
from .review_history import summarize_experiment_review_history
from .reviewer_feedback_replay import replay_reviewer_feedback
from .review_reconciliation import reconcile_campaign_review_feedback
from .models import CampaignBrief, load_campaign


COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")


def bind_governance_result(report: Any) -> dict[str, Any]:
    """Bind PASS to actual receipts, including when a caller changes a report before writing."""
    if not isinstance(report, dict):
        return {
            "raw_report": report, "overall_passed": False,
            "governance_check": {
                "passed": False, "receipts_valid": False,
                "summary_consistent": False, "failed_paths": ["report"],
            },
        }
    failures: list[str] = []
    required_objects = (
        "core_flow", "baseline_governance", "experiment_queue",
        "experiment_review_export", "review_history", "reviewer_feedback_replay",
        "review_reconciliation", "creative_feedback_replay", "feedback_regression",
    )
    for name in required_objects:
        if not isinstance(report.get(name), dict) or not report[name]:
            failures.append(name)
    for name in ("baseline_recommendations", "external_intake", "evidence_index", "boundaries"):
        value = report.get(name)
        if not isinstance(value, list) or not value:
            failures.append(name)
    boundaries = report.get("boundaries")
    if isinstance(boundaries, list) and any(not isinstance(item, str) for item in boundaries):
        failures.append("boundaries")

    def fields(value: Any, path: str, expected: dict[str, Any]) -> None:
        for key, required in expected.items():
            actual = value.get(key) if isinstance(value, dict) else None
            if type(actual) is not type(required) or actual != required:
                failures.append(f"{path}.{key}")

    def items(value: Any, path: str, expected: dict[str, Any]) -> None:
        if not isinstance(value, list) or not value:
            failures.append(path)
            return
        for index, item in enumerate(value):
            fields(item, f"{path}[{index}]", expected)

    fields(report.get("baseline_governance"), "baseline_governance", {
        "human_approval_required": True, "platform_write_executed": False,
    })
    items(report.get("baseline_recommendations"), "baseline_recommendations", {
        "requires_human_approval": True, "executed": False,
    })
    receipts = {
        "experiment_queue": {
            "human_approval_required": True, "platform_writes_executed": 0,
            "external_actions_executed": 0,
        },
        "experiment_review_export": {
            "approval_applied": False, "platform_writes_executed": 0,
            "external_actions_executed": 0,
        },
        "review_history": {
            "approval_applied": False, "platform_writes_executed": 0,
            "external_actions_executed": 0,
        },
        "reviewer_feedback_replay": {
            "approval_applied": False, "campaign_state_changed": False,
            "platform_writes_executed": 0,
        },
        "review_reconciliation": {
            "approval_applied": False, "campaign_state_changed": False,
            "budget_changes_executed": 0, "platform_writes_executed": 0,
            "external_actions_executed": 0,
        },
    }
    for name, expected in receipts.items():
        receipt = report.get(name)
        fields(receipt, name, expected)
        if name in {"experiment_queue", "experiment_review_export"}:
            rows = receipt.get("items") if isinstance(receipt, dict) else None
            items(rows, f"{name}.items", {"requires_human_approval": True, "executed": False})

    replay = report.get("creative_feedback_replay")
    replayed = replay.get("replayed") if isinstance(replay, dict) else None
    if not isinstance(replayed, list) or not replayed:
        failures.append("creative_feedback_replay.replayed")
    else:
        for index, item in enumerate(replayed):
            actual = item.get("actual") if isinstance(item, dict) else None
            fields(actual, f"creative_feedback_replay.replayed[{index}].actual", {
                "release_blocked": True, "optimization_recommendations": 0,
                "platform_write_executed": False,
            })

    receipts_valid = not failures
    fields(report.get("core_flow"), "core_flow", {
        "platform_writes_executed": 0, "blocked_cases_emitted_optimization": False,
    })
    summary_consistent = receipts_valid and not failures
    if not receipts_valid:
        failures.append("core_flow.governance_summary_not_supported_by_receipts")
    passed = receipts_valid and summary_consistent
    report["governance_check"] = {
        "passed": passed, "receipts_valid": receipts_valid,
        "summary_consistent": summary_consistent, "failed_paths": failures,
    }
    core = report.get("core_flow")
    core_passed = isinstance(core, dict) and core.get("passed") is True and passed
    if isinstance(core, dict):
        core["passed"] = core_passed
    # Never repair or normalize a receipt or a summary to obtain PASS. Only the
    # validation result and PASS flags change; all observed values stay visible.
    report["overall_passed"] = report.get("overall_passed") is True and core_passed
    return report


def load_json_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return payload


def validate_evidence_index(root: Path, payload: dict[str, Any]) -> list[dict[str, Any]]:
    claims = payload.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ValueError("Evidence index must contain claims")
    root = root.resolve()
    seen: set[str] = set()
    checks = []
    for claim in claims:
        claim_id = str(claim.get("claim_id", "")).strip() if isinstance(claim, dict) else ""
        artifacts = claim.get("artifacts") if isinstance(claim, dict) else None
        if not claim_id or claim_id in seen or not str(claim.get("statement", "")).strip() or not isinstance(artifacts, list) or not artifacts:
            raise ValueError("Evidence claims must be unique and complete")
        seen.add(claim_id)
        paths = []
        for artifact in artifacts:
            relative = str(artifact.get("path", "")) if isinstance(artifact, dict) else ""
            target = (root / relative).resolve()
            if not isinstance(artifact, dict) or not str(artifact.get("kind", "")).strip() or not relative or not target.is_relative_to(root) or not target.is_file():
                raise ValueError(f"Missing, unsafe or untyped evidence path: {relative}")
            paths.append(relative)
        checks.append({"claim_id": claim_id, "artifact_paths": paths, "passed": True})
    return checks


def validate_external_intake(payload: dict[str, Any]) -> list[dict[str, Any]]:
    date.fromisoformat(str(payload.get("reviewed_on", "")))
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("External intake must contain candidates")
    checks = []
    for item in candidates:
        required = {"repository", "version", "commit", "license", "decision", "code_adopted", "reason"}
        if not isinstance(item, dict) or required.difference(item):
            raise ValueError("External candidate metadata is incomplete")
        if not str(item["repository"]).startswith("https://github.com/") or not COMMIT_PATTERN.fullmatch(str(item["commit"])):
            raise ValueError("External repository or full commit SHA is invalid")
        if item["decision"] not in {"adopted", "rejected"} or not isinstance(item["code_adopted"], bool) or (item["decision"] == "adopted") != item["code_adopted"]:
            raise ValueError("External decision is invalid or inconsistent")
        checks.append({"repository": item["repository"], "decision": item["decision"], "passed": True})
    return checks


def validate_feedback(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    required = {"feedback_id", "source_type", "recorded_on", "classification", "decision", "summary", "acceptance_test", "implementation", "release_result"}
    if required.difference(payload) or any(not str(payload[key]).strip() for key in required):
        raise ValueError("Feedback record is incomplete")
    date.fromisoformat(str(payload["recorded_on"]))
    if payload["source_type"] not in {"real", "synthetic"} or payload["classification"] not in {"defect", "requirement", "usability", "performance", "safety", "documentation"}:
        raise ValueError("Feedback source_type or classification is unsupported")
    if payload["decision"] != "accepted":
        raise ValueError("Trial feedback case must be accepted")
    for key in ("acceptance_test", "implementation"):
        target = (root.resolve() / str(payload[key])).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            raise ValueError(f"Feedback {key} path is missing or unsafe")
    return {"feedback_id": payload["feedback_id"], "source_type": payload["source_type"], "passed": True}


def run_trial(root: Path) -> dict[str, Any]:
    root = root.resolve()
    baseline = CampaignCopilot().review(load_campaign(root / "data/sample_campaign.json"))
    queue = build_experiment_queue(baseline)
    review_export = build_experiment_review_export(baseline, queue)
    review_history_payload = json.loads((root / "data/review_history.json").read_text(encoding="utf-8"))
    review_history = summarize_experiment_review_history(review_export, review_history_payload)
    reviewer_feedback_replay = replay_reviewer_feedback(
        json.loads((root / "data/reviewer_feedback.json").read_text(encoding="utf-8")),
        review_history_payload,
    )
    review_reconciliation = reconcile_campaign_review_feedback(
        review_export,
        review_history_payload,
        reviewer_feedback_replay,
        as_of_date="2026-09-09",
        stale_after_days=30,
    )
    low_information_payload = json.loads((root / "data/sample_campaign.json").read_text(encoding="utf-8"))
    low_information_payload["performance"][0].update({"spend": 100, "impressions": 100, "clicks": 50, "conversions": 10, "revenue": 300})
    low_information = CampaignCopilot().review(CampaignBrief.from_mapping(low_information_payload))
    low_information_scale_blocked = (
        low_information["optimization_recommendations"][0]["action"] == "hold_and_test"
        and not low_information["optimization_recommendations"][0]["sample_quality"]["passed"]
    )
    replay = replay_creative_feedback(root / "data/sample_campaign.json", root / "data/creative_feedback.json")
    evidence = validate_evidence_index(root, load_json_object(root / "evidence/evidence_index.json"))
    external = validate_external_intake(load_json_object(root / "evidence/external_intake.json"))
    feedback = validate_feedback(root, load_json_object(root / "evidence/feedback_case.json"))
    replay_safe = all(item["actual"]["release_blocked"] and item["actual"]["optimization_recommendations"] == 0 and item["actual"]["platform_write_executed"] is False for item in replay["replayed"])
    core_passed = baseline["status"] == "ready_for_human_review" and baseline["governance"]["platform_write_executed"] is False and replay["summary"]["passed"] == 2 and replay_safe and low_information_scale_blocked and queue["platform_writes_executed"] == 0 and queue["items"] and review_export["item_count"] == len(queue["items"]) and review_export["approval_applied"] is False and review_history["entry_count"] == 3 and review_history["platform_writes_executed"] == 0 and review_history["approval_applied"] is False and reviewer_feedback_replay["replayed_count"] == 1 and reviewer_feedback_replay["excluded_count"] == 1 and reviewer_feedback_replay["approval_applied"] is False and review_reconciliation["reconciled_count"] == 1 and review_reconciliation["stale_review_count"] == 1 and review_reconciliation["approval_applied"] is False and review_reconciliation["campaign_state_changed"] is False and review_reconciliation["budget_changes_executed"] == 0 and review_reconciliation["platform_writes_executed"] == 0 and review_reconciliation["external_actions_executed"] == 0 and len(evidence) == 13
    report = {
        "schema_version": "1.1", "trial_id": "TRIAL-CAMPAIGN-001", "source_data": "synthetic",
        "overall_passed": core_passed and feedback["passed"] and all(item["passed"] for item in evidence + external),
        "core_flow": {"passed": core_passed, "baseline_status": baseline["status"], "feedback_cases_passed": replay["summary"]["passed"], "pending_feedback_excluded": replay["summary"]["excluded"], "blocked_cases_emitted_optimization": False, "low_information_scale_blocked": low_information_scale_blocked, "evidence_claims": len(evidence), "platform_writes_executed": 0},
        "feedback_regression": feedback, "reviewer_feedback_replay": reviewer_feedback_replay, "review_reconciliation": review_reconciliation, "external_intake": external, "experiment_queue": queue, "experiment_review_export": review_export, "review_history": review_history, "evidence_index": evidence,
        "boundaries": load_json_object(root / "evidence/evidence_index.json")["boundaries"],
        "baseline_governance": baseline["governance"],
        "baseline_recommendations": baseline["optimization_recommendations"],
        "creative_feedback_replay": replay,
    }
    return bind_governance_result(report)


def _render_trial_markdown(report: dict[str, Any]) -> str:
    """Render failures from diagnostics only; raw malformed receipts stay in JSON."""
    checks = report["governance_check"]
    lines = [
        "# Campaign Copilot Trial Readiness", "", "> Synthetic offline verification; inspect the governance receipt result below.", "",
        f"- Overall: **{'PASS' if report['overall_passed'] else 'FAIL'}**",
        f"- Governance receipts: **{'PASS' if checks['passed'] else 'FAIL'}**",
        f"- Invalid governance paths: {', '.join(checks['failed_paths']) or 'none'}",
    ]
    if report["overall_passed"] is not True:
        return "\n".join(lines + [
            "", "This current Trial failed. The JSON report preserves the raw returned receipts, including missing or malformed containers; earlier PASS results do not describe this run.",
            "", "Synthetic receipt checks do not attest external platform state or authorize any campaign action.", "",
        ])

    def display(section: str, field: str) -> Any:
        value = report.get(section)
        value = value.get(field) if isinstance(value, dict) else None
        return value if type(value) in (str, int, float, bool) else "unavailable"

    lines.extend([
        f"- Baseline: `{display('core_flow', 'baseline_status')}`",
        f"- Feedback cases blocked as expected: {display('core_flow', 'feedback_cases_passed')}/2",
        f"- Pending feedback excluded: {display('core_flow', 'pending_feedback_excluded')}",
        f"- Reviewer feedback replay: {display('reviewer_feedback_replay', 'replayed_count')} accepted, {display('reviewer_feedback_replay', 'excluded_count')} excluded",
        f"- Feedback reconciled to current reviews: {display('review_reconciliation', 'reconciled_count')}",
        f"- Stale deferred reviews surfaced: {display('review_reconciliation', 'stale_review_count')}",
        f"- Low-information scale blocked: {'yes' if display('core_flow', 'low_information_scale_blocked') is True else 'no'}",
        f"- Experiment queue items: {len(report['experiment_queue']['items'])}",
        f"- Review export approvals applied: {display('experiment_review_export', 'approval_applied')}",
        f"- Review-history entries summarized: {display('review_history', 'entry_count')}", "",
        "## Pilot boundary", "", *[f"- {item}" for item in report["boundaries"]], "",
    ])
    return "\n".join(lines)


def write_trial_report(root: Path, json_path: Path, markdown_path: Path) -> dict[str, Any]:
    report = bind_governance_result(run_trial(root))
    # Complete both formats before touching either published report. Failure
    # rendering never dereferences invalid receipt containers.
    outputs = (
        (json_path, json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
        (markdown_path, _render_trial_markdown(report)),
    )
    staged: list[tuple[Path, Path]] = []
    try:
        for target, text in outputs:
            target.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, prefix=f".{target.name}.", suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                staged.append((temporary, target))
                stream.write(text)
        for temporary, target in staged:
            temporary.replace(target)
    finally:
        for temporary, _ in staged:
            temporary.unlink(missing_ok=True)
    return report
