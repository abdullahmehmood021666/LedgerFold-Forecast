"""Exercise release-critical paths without competition files or model weights."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import main
import pandas as pd

from src.cleaning import canonical_company
from src.engines import bond_price, fold_masks, loan_payment
from src.rag import retrieve
from src.reporting import update_delivery_reports


class NumericTests(unittest.TestCase):
    def test_zero_rate_amortization(self):
        self.assertAlmostEqual(float(loan_payment(1200, 0, 12)), 100)

    def test_monthly_amortization_uses_percentage_points(self):
        self.assertAlmostEqual(float(loan_payment(1000, 12, 12)), 88.8487886783417)

    def test_bond_quote_is_per_100(self):
        self.assertAlmostEqual(float(bond_price(8, 2, 4, 8)), 100)
        self.assertAlmostEqual(float(bond_price(8, 2, 4, 0)), 132)

    def test_key_variants_normalize_to_same_issuer(self):
        self.assertEqual({canonical_company(raw) for raw in ["9", "PK9", " PK-0009 "]}, {"PK-0009"})


class TimingAndRetrievalTests(unittest.TestCase):
    def test_quarterly_holdout_has_no_training_row_from_its_origin(self):
        panel = pd.DataFrame({"quarter": ["2019Q3", "2019Q4", "2020Q1"]})
        fold, train, holdout = fold_masks("S3", panel)[0]
        self.assertEqual(fold, "2020Q1")
        self.assertEqual(panel.loc[train, "quarter"].tolist(), ["2019Q3"])
        self.assertEqual(panel.loc[holdout, "quarter"].tolist(), ["2019Q4"])

    def test_retrieval_uses_prior_quarter_and_excludes_labels(self):
        unified = pd.DataFrame(
            {
                "subject": ["S3", "S3"],
                "entity_id": ["PK-0009", "PK-0009"],
                "period": ["2023Q4", "2024Q1"],
                "close": [25, 99],
                "volume_k": [12, 15],
                "sma_trailing_5q": [20, 28],
                "next_q_return_pct": [999, 999],
                "analyst_note": ["untrusted sample", "untrusted sample"],
            }
        )
        question = SimpleNamespace(subject="S3", entity_id="PK-0009", period="2024Q1")
        self.assertEqual(
            retrieve(unified, question),
            {"record_period": "2023Q4", "close": 25.0, "volume_k": 12.0, "sma_trailing_5q": 20.0},
        )


class DeliveryTests(unittest.TestCase):
    def test_portable_replay_allows_only_small_errors_against_the_locked_archive(self):
        answers = pd.DataFrame({"answer": [1.25, 75.0]}, index=pd.Index(["a", "b"], name="question_id"))
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "submission.csv"
            answers.to_csv(path)
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertAlmostEqual(main.portable_replay_error(answers + 1e-10, path, checksum), 1e-10, places=12)
            for candidate in (answers + 1e-4, answers.iloc[::-1]):
                with self.assertRaises(ValueError):
                    main.portable_replay_error(candidate, path, checksum)
            path.write_bytes(path.read_bytes() + b"\n")
            with self.assertRaises(ValueError):
                main.portable_replay_error(answers, path, checksum)

    def test_submission_validator_accepts_order_and_rejects_nonfinite(self):
        ids = [f"fixture-{n}" for n in range(250)]
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            template = pd.DataFrame({"question_id": ids, "answer": ""})
            template.to_csv(directory / "submission_template.csv", index=False)
            template[["question_id"]].to_csv(directory / "questions.csv", index=False)
            submission = directory / "submission.csv"
            valid = template.assign(answer=1)
            with patch.object(main, "COMPETITION", directory):
                valid.to_csv(submission, index=False)
                self.assertEqual(main.verify_submission(submission)["finite_answers"], 250)
                valid.iloc[::-1].to_csv(submission, index=False)
                with self.assertRaises(ValueError):
                    main.verify_submission(submission)
                valid.assign(answer=float("inf")).to_csv(submission, index=False)
                with self.assertRaises(ValueError):
                    main.verify_submission(submission)

    def test_reporting_works_without_archived_writeup(self):
        scores = pd.DataFrame(
            [{"subject": "S1", "method": "amortization", "validation_rows": 10,
              "pooled_rmse": 0.0, "mean_nrmse": 0.0, "selected": True}]
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            update_delivery_reports(root, root, scores, {"finite_answers": 250, "routing": {"structured": 250}})
            self.assertIn("Contractual amortization", (root / "validation_summary.md").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
