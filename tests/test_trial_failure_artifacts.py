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


class TrialFailureArtifactTests(unittest.TestCase):
    def test_malformed_containers_replace_previous_pass_pair_and_preserve_raw(self):
        safe = trial.run_trial(ROOT)
        sections = (
            "core_flow", "experiment_queue", "experiment_review_export", "review_history",
            "reviewer_feedback_replay", "review_reconciliation", "baseline_governance",
            "creative_feedback_replay", "feedback_regression", "baseline_recommendations",
            "external_intake", "evidence_index", "boundaries",
        )
        mutations = (MISSING, None, "invalid", 0, False, [], {})
        with TemporaryDirectory() as directory:
            case = Path(directory)
            jp, mp = case / "reports/trial_report.json", case / "reports/trial_report.md"
            for section in sections:
                for value in mutations:
                    with self.subTest(section=section, value=repr(value)):
                        trial.write_trial_report(ROOT, jp, mp)
                        self.assertIs(json.loads(jp.read_bytes())["overall_passed"], True)
                        self.assertIn("Overall: **PASS**", mp.read_text(encoding="utf-8"))
                        changed = copy.deepcopy(safe)
                        if value is MISSING:
                            del changed[section]
                        else:
                            changed[section] = copy.deepcopy(value)
                        with patch.object(trial, "run_trial", return_value=changed), patch.object(trial_cli.Path, "cwd", return_value=case), redirect_stdout(io.StringIO()) as stdout:
                            with self.assertRaises(SystemExit) as raised:
                                trial_cli.main()
                        self.assertEqual(raised.exception.code, 1)
                        self.assertEqual(stdout.getvalue().strip(), "Trial readiness: FAIL")
                        disk = json.loads(jp.read_bytes())
                        self.assertIs(disk["overall_passed"], False)
                        self.assertIn("Overall: **FAIL**", mp.read_text(encoding="utf-8"))
                        self.assertNotIn("Overall: **PASS**", mp.read_text(encoding="utf-8"))
                        if value is MISSING:
                            self.assertNotIn(section, disk)
                        elif section == "core_flow" and isinstance(value, dict):
                            self.assertEqual(disk[section], {"passed": False})
                        else:
                            self.assertEqual(disk[section], value)
                            self.assertIs(type(disk[section]), type(value))
                        self.assertTrue(disk["governance_check"]["failed_paths"])
                        self.assertFalse(list(case.rglob("*.tmp")))

    def test_nonobject_final_report_keeps_raw_input_and_replaces_pass(self):
        with TemporaryDirectory() as directory:
            jp, mp = Path(directory) / "report.json", Path(directory) / "report.md"
            for value in (None, [], "bad report", 7, False):
                with self.subTest(value=value):
                    trial.write_trial_report(ROOT, jp, mp)
                    with patch.object(trial, "run_trial", return_value=value):
                        report = trial.write_trial_report(ROOT, jp, mp)
                    self.assertIs(report["overall_passed"], False)
                    self.assertEqual(json.loads(jp.read_bytes())["raw_report"], value)
                    self.assertIn("Overall: **FAIL**", mp.read_text(encoding="utf-8"))

    def test_complete_output_pair_is_staged_before_first_replacement(self):
        with TemporaryDirectory() as directory:
            case = Path(directory)
            jp, mp = case / "report.json", case / "report.md"
            trial.write_trial_report(ROOT, jp, mp)
            old_bytes = (jp.read_bytes(), mp.read_bytes())
            report = trial.run_trial(ROOT)
            report["review_history"] = None
            original_replace = Path.replace
            replacements = []

            def observe_replace(temporary, target):
                if not replacements:
                    self.assertEqual((jp.read_bytes(), mp.read_bytes()), old_bytes)
                    staged = list(case.glob("*.tmp"))
                    self.assertEqual(len(staged), 2)
                    texts = [p.read_text(encoding="utf-8") for p in staged]
                    self.assertTrue(any('"overall_passed": false' in text for text in texts))
                    self.assertTrue(any("Overall: **FAIL**" in text for text in texts))
                replacements.append(target)
                return original_replace(temporary, target)

            with patch.object(trial, "run_trial", return_value=report), patch.object(Path, "replace", observe_replace):
                trial.write_trial_report(ROOT, jp, mp)
            self.assertEqual(replacements, [jp, mp])
            self.assertFalse(list(case.glob("*.tmp")))


if __name__ == "__main__":
    unittest.main()
