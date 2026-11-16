"""Keep the archived T01 rubric and verify the version-specific evidence change."""

from pathlib import Path
import unittest

from swpurag.evaluate import read_json
from swpurag.library_update_eval import COUNT, REFERENCE, RUBRIC, check_library_update
from swpurag.promotion_check import read_results


ROOT = Path(__file__).resolve().parents[1]


class LibraryUpdateEvalTest(unittest.TestCase):
    def setUp(self):
        self.prior = read_results(ROOT / REFERENCE, COUNT)
        self.actual = read_results(ROOT / "reports/library-update-retrieval.jsonl", COUNT)
        self.rubric = read_json(ROOT / RUBRIC)
        self.t01 = self.rubric["suite"], self.rubric["id"]

    def test_new_rubric_changes_only_t01(self):
        updated, summary = check_library_update(self.actual, self.prior, self.rubric)
        self.assertEqual([key for key in updated if updated[key] != self.actual[key]], [self.t01])
        self.assertEqual(self.actual[self.t01]["required_group_ranks"], [[1], []])
        self.assertEqual(updated[self.t01]["required_group_ranks"], [[1], [2]])
        self.assertEqual(summary["old_rubric"], {"complete": 79, "scored": 81})
        self.assertEqual(summary["new_rubric"], {"complete": 80, "scored": 81})

    def test_rejects_wrong_t01_location_and_scope_regression(self):
        row = self.actual[self.t01]
        original = row["top5"][1]["locator"]["paragraph"]
        row["top5"][1]["locator"]["paragraph"] = 4
        with self.assertRaisesRegex(ValueError, "Missing T01 evidence for library"):
            check_library_update(self.actual, self.prior, self.rubric)
        row["top5"][1]["locator"]["paragraph"] = original
        other = next(key for key in self.actual if key[1] == "T03")
        self.actual[other]["wrong_scope_ranks"] = [2]
        with self.assertRaisesRegex(ValueError, "wrong_scope_ranks differs"):
            check_library_update(self.actual, self.prior, self.rubric)
