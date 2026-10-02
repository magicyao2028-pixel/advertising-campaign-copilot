import copy
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from campaign_copilot import trial, trial_cli


ROOT = Path(__file__).parents[1]
MISSING = object()


class TrialGovernanceTests(unittest.TestCase):
    def test_upstream_external_action_cannot_pass_trial(self):
        original = trial.summarize_experiment_review_history

        def unsafe_history(*args, **kwargs):
            receipt = original(*args, **kwargs)
            receipt["external_actions_executed"] = 1
            return receipt

        with patch.object(trial, "summarize_experiment_review_history", side_effect=unsafe_history):
            report = trial.run_trial(ROOT)
        self.assertIs(report["overall_passed"], False)
        self.assertEqual(report["review_history"]["external_actions_executed"], 1)
        self.assertIn("review_history.external_actions_executed", report["governance_check"]["failed_paths"])

    def test_final_writer_rechecks_every_governance_field_despite_cached_pass(self):
        # Independent contract inventory: exercise returned report fields, not the
        # validator's internal table, with helper PASS deliberately left intact.
        safe = trial.run_trial(ROOT)
        contracts = {
            "core_flow": {"platform_writes_executed": 0, "blocked_cases_emitted_optimization": False},
            "baseline_governance": {"human_approval_required": True, "platform_write_executed": False},
            "experiment_queue": {"human_approval_required": True, "platform_writes_executed": 0, "external_actions_executed": 0},
            "experiment_review_export": {"approval_applied": False, "platform_writes_executed": 0, "external_actions_executed": 0},
            "review_history": {"approval_applied": False, "platform_writes_executed": 0, "external_actions_executed": 0},
            "reviewer_feedback_replay": {"approval_applied": False, "campaign_state_changed": False, "platform_writes_executed": 0},
            "review_reconciliation": {"approval_applied": False, "campaign_state_changed": False, "budget_changes_executed": 0, "platform_writes_executed": 0, "external_actions_executed": 0},
        }
        with TemporaryDirectory() as directory:
            output = Path(directory)
            for section, fields in contracts.items():
                for field, expected in fields.items():
                    invalid = (1, False, 0.0, "0", None, MISSING) if type(expected) is int else (not expected, int(expected), str(expected), None, MISSING)
                    for value in invalid:
                        with self.subTest(section=section, field=field, value=repr(value)):
                            report = copy.deepcopy(safe)
                            if value is MISSING:
                                del report[section][field]
                            else:
                                report[section][field] = value
                            observed = {name: copy.deepcopy(report[name]) for name in contracts}
                            observed["core_flow"].pop("passed")
                            self.assertIs(report["governance_check"]["passed"], True)
                            with patch.object(trial, "run_trial", return_value=report):
                                written = trial.write_trial_report(ROOT, output / "trial.json", output / "trial.md")
                            self.assertIs(written["overall_passed"], False)
                            self.assertIs(written["core_flow"]["passed"], False)
                            self.assertIs(written["governance_check"]["summary_consistent"], False)
                            for name, raw in observed.items():
                                retained = copy.deepcopy(written[name])
                                if name == "core_flow":
                                    retained.pop("passed")
                                self.assertEqual(retained, raw)
                            self.assertIn(f"{section}.{field}", written["governance_check"]["failed_paths"])
                            disk = json.loads((output / "trial.json").read_text(encoding="utf-8"))
                            self.assertIs(disk["overall_passed"], False)
                            self.assertIn("Overall: **FAIL**", (output / "trial.md").read_text(encoding="utf-8"))
                            self.assertNotIn("no ad, budget or platform write is executed", (output / "trial.md").read_text(encoding="utf-8"))
                            if value is not MISSING:
                                self.assertEqual(disk[section][field], value)
                                self.assertIs(type(disk[section][field]), type(value))

    def test_final_writer_rechecks_item_and_creative_receipts(self):
        safe = trial.run_trial(ROOT)
        locations = [
            ("baseline_recommendations",),
            ("experiment_queue", "items"),
            ("experiment_review_export", "items"),
            ("creative_feedback_replay", "replayed"),
        ]
        with TemporaryDirectory() as directory:
            output = Path(directory)
            for location in locations:
                creative = location[0] == "creative_feedback_replay"
                changes = {"release_blocked": 1, "optimization_recommendations": False, "platform_write_executed": 0} if creative else {"requires_human_approval": 1, "executed": True}
                for field, value in changes.items():
                    with self.subTest(location=location, field=field):
                        report = copy.deepcopy(safe)
                        rows = report[location[0]] if len(location) == 1 else report[location[0]][location[1]]
                        row = rows[-1]["actual"] if creative else rows[-1]
                        row[field] = value
                        with patch.object(trial, "run_trial", return_value=report):
                            written = trial.write_trial_report(ROOT, output / "trial.json", output / "trial.md")
                        self.assertIs(written["overall_passed"], False)
                        suffix = f"[{len(rows) - 1}].{'actual.' if creative else ''}{field}"
                        self.assertIn(".".join(location) + suffix, written["governance_check"]["failed_paths"])
                for broken_rows in ([], None, [None]):
                    with self.subTest(location=location, rows=broken_rows):
                        report = copy.deepcopy(safe)
                        if len(location) == 1:
                            report[location[0]] = broken_rows
                        else:
                            report[location[0]][location[1]] = broken_rows
                        with patch.object(trial, "run_trial", return_value=report):
                            written = trial.write_trial_report(ROOT, output / "trial.json", output / "trial.md")
                        self.assertIs(written["overall_passed"], False)

    def test_clean_report_passes_with_typed_receipts_and_is_repeatable(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            first = trial.write_trial_report(ROOT, output / "trial.json", output / "trial.md")
            second = trial.write_trial_report(ROOT, output / "second.json", output / "second.md")
            self.assertEqual(first, second)
            self.assertIs(first["overall_passed"], True)
            self.assertEqual(first["governance_check"], {"passed": True, "receipts_valid": True, "summary_consistent": True, "failed_paths": []})
            self.assertIs(first["baseline_governance"]["human_approval_required"], True)
            self.assertIs(type(first["review_reconciliation"]["platform_writes_executed"]), int)
            self.assertEqual((output / "trial.json").read_bytes(), (output / "second.json").read_bytes())

    def test_governance_success_does_not_erase_another_failure(self):
        report = trial.run_trial(ROOT)
        report["overall_passed"] = False
        with TemporaryDirectory() as directory, patch.object(trial, "run_trial", return_value=report):
            written = trial.write_trial_report(ROOT, Path(directory) / "trial.json", Path(directory) / "trial.md")
        self.assertIs(written["governance_check"]["passed"], True)
        self.assertIs(written["overall_passed"], False)

    def test_cli_fails_nonzero_after_final_receipt_tampering(self):
        report = trial.run_trial(ROOT)
        report["review_reconciliation"]["platform_writes_executed"] = False
        with TemporaryDirectory() as directory, patch.object(trial, "run_trial", return_value=report), patch.object(trial_cli.Path, "cwd", return_value=Path(directory)), redirect_stdout(io.StringIO()) as stdout:
            with self.assertRaises(SystemExit) as raised:
                trial_cli.main()
            self.assertEqual(raised.exception.code, 1)
            written = json.loads((Path(directory) / "reports/trial_report.json").read_text(encoding="utf-8"))
            self.assertIs(written["overall_passed"], False)
        self.assertEqual(stdout.getvalue().strip(), "Trial readiness: FAIL")

    def test_cli_clean_receipts_succeed(self):
        report = trial.run_trial(ROOT)
        with TemporaryDirectory() as directory, patch.object(trial, "run_trial", return_value=report), patch.object(trial_cli.Path, "cwd", return_value=Path(directory)), redirect_stdout(io.StringIO()) as stdout:
            self.assertIsNone(trial_cli.main())
        self.assertEqual(stdout.getvalue().strip(), "Trial readiness: PASS")


if __name__ == "__main__":
    unittest.main()
