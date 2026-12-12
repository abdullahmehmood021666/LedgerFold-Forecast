"""Build and verify competition answers from the bundled files."""

import argparse
import hashlib
import csv
import json
import math
import os
import tempfile
from pathlib import Path

# Bound BLAS and OpenMP before importing numerical libraries.
for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "2"

import numpy as np
import pandas as pd

from src.cleaning import SUBJECTS, canonical_company, clean_all, unified_csv
from src.diagnostics import add_cross_source_findings, cleaning_impacts
from src.engines import INITIAL, predict_frames, prepare_frames, validation
from src.reporting import update_delivery_reports

ROOT = Path(__file__).resolve().parent
COMPETITION = ROOT / "finance-ml-challenge-participants-main"
REPORTS = ROOT / "reports"
RESULTS = ROOT / "results"
HISTORY = RESULTS / "archive"
SUBMISSION = RESULTS / "submission.csv"
KEYS = ["subject", "entity_id", "period"]
BENCHMARK = ROOT / "docs" / "benchmark.json"
PORTABLE_REPLAY_TOLERANCE = 1e-8


def read_questions():
    questions = pd.read_csv(COMPETITION / "questions.csv", dtype=str, keep_default_na=False)
    if (len(questions) != 250 or not questions.question_id.is_unique
            or questions.subject.value_counts().to_dict() != dict.fromkeys(SUBJECTS, 50)):
        raise ValueError("Expected 250 unique questions with 50 questions per subject")
    companies = questions.subject.isin(["S3", "S4"])
    questions.loc[companies, "entity_id"] = questions.loc[companies, "entity_id"].map(canonical_company)
    return questions


def verify_submission(path):
    with (COMPETITION / "submission_template.csv").open(newline="", encoding="utf-8-sig") as handle:
        expected = [row["question_id"] for row in csv.DictReader(handle)]
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ["question_id", "answer"]:
            raise ValueError("Submission columns must be question_id,answer")
        rows = list(reader)
    ids = [row["question_id"] for row in rows]
    if ids != expected or len(ids) != 250 or len(set(ids)) != 250:
        raise ValueError("Submission IDs do not match template order or uniqueness")
    with (COMPETITION / "questions.csv").open(newline="", encoding="utf-8-sig") as handle:
        if set(ids) != {row["question_id"] for row in csv.DictReader(handle)}:
            raise ValueError("Submission IDs do not match all questions")
    if any(set(row) != {"question_id", "answer"} or not math.isfinite(float(row["answer"])) for row in rows):
        raise ValueError("Each answer must be a finite number and each row must have two fields")
    return {"rows": len(rows), "unique_ids": len(set(ids)), "template_order": True, "finite_answers": len(rows)}


def write_submission(diagnostics, path):
    template_ids = pd.read_csv(COMPETITION / "submission_template.csv", dtype=str).question_id
    answers = diagnostics.set_index("question_id").reindex(template_ids)[["answer"]]
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.stem + "-", suffix=".tmp", delete=False)
    temporary = Path(handle.name)
    handle.close()
    try:
        answers.to_csv(temporary, float_format="%.10f")
        status = verify_submission(temporary)
        updated = temporary.read_bytes()
        if path.exists():
            previous = path.read_bytes()
            if updated == previous:
                return status
            verify_submission(path)
            digest = hashlib.sha256(previous).hexdigest()[:12]
            HISTORY.mkdir(parents=True, exist_ok=True)
            backup = HISTORY / f"{path.stem}_{digest}.csv"
            if not backup.exists():
                backup.write_bytes(previous)
        temporary.replace(path)
        return status
    finally:
        temporary.unlink(missing_ok=True)


def read_benchmark():
    return json.loads(BENCHMARK.read_text(encoding="utf-8"))


def require_competition_inputs():
    filenames = ["questions.csv", "submission_template.csv"]
    filenames.extend(f"{entry[0]}.csv" for entry in SUBJECTS.values())
    missing = [name for name in filenames if not (COMPETITION / name).is_file()]
    if missing:
        raise ValueError(
            f"Missing participant kit files under {COMPETITION.name}: {', '.join(missing)}. "
            "Follow the README instructions to obtain the organizer's kit."
        )


def attach_predictions(questions, estimates):
    diagnostics = questions.merge(estimates, on=KEYS, how="left", validate="many_to_one")
    unmatched = diagnostics.loc[diagnostics.method.isna(), "question_id"]
    if not unmatched.empty:
        raise ValueError(f"Unmatched questions: {unmatched.tolist()}")
    return diagnostics


def portable_replay_error(answers, archive, expected_sha256):
    """Check values against the locked CSV under a small absolute tolerance."""
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected_sha256:
        raise ValueError("The portable replay reference does not match the archived checksum")
    reference = pd.read_csv(archive, index_col="question_id", dtype={"question_id": str}, float_precision="round_trip")
    if not answers.index.equals(reference.index):
        raise ValueError("Portable replay does not match archived question IDs and order")
    error = (answers.answer - reference.answer).abs()
    if not np.isfinite(error).all() or error.max() > PORTABLE_REPLAY_TOLERANCE:
        raise ValueError(
            f"Portable replay differs by up to {error.max():.12g}; "
            f"allowed absolute error is {PORTABLE_REPLAY_TOLERANCE:.0e}"
        )
    return float(error.max())


def replay_verified(portable=False):
    """Recompute the frozen competition CSV in memory using the original files."""
    benchmark = read_benchmark()
    submission = benchmark["verified_submission"]
    for name, expected in benchmark["participant_kit"]["sha256"].items():
        path = COMPETITION / name
        if not path.is_file():
            raise ValueError(f"Missing original kit file for exact replay: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Original kit file differs from the benchmark: {name}")

    cleaned, _ = clean_all(COMPETITION)
    frames = prepare_frames(cleaned)
    estimates = predict_frames(frames, submission["methods"], full=True)
    diagnostics = attach_predictions(read_questions(), estimates)
    order = pd.read_csv(COMPETITION / "submission_template.csv", dtype=str).question_id
    if not order.is_unique or set(order) != set(diagnostics.question_id):
        raise ValueError("Replay template IDs do not match the complete question set")
    answers = diagnostics.set_index("question_id").loc[order, ["answer"]]
    if len(answers) != submission["answers"] or not np.isfinite(answers.answer).all():
        raise ValueError("Replay did not produce all required finite answers")
    decimals = submission["answer_decimal_places"]
    lines = answers.to_csv(float_format=f"%.{decimals}f", lineterminator="\r\n")
    sha256 = hashlib.sha256(lines.encode("utf-8")).hexdigest()
    matches_archive = sha256 == submission["sha256"]
    if not matches_archive and not portable:
        raise ValueError(f"Replay produced {sha256} instead of the archived submission checksum")
    result = {"rows": len(answers), "sha256": sha256, "matches_archived_submission": matches_archive}
    if portable:
        archive = HISTORY / "submission_verified_before_last_check.csv"
        result["max_absolute_error"] = portable_replay_error(answers, archive, submission["sha256"])
        result["absolute_tolerance"] = PORTABLE_REPLAY_TOLERANCE
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    exclusive = parser.add_mutually_exclusive_group()
    exclusive.add_argument("--initial", action="store_true", help="Generate the quick submission without comparison")
    exclusive.add_argument("--verify", action="store_true", help="Verify the existing submission without regenerating it")
    exclusive.add_argument("--replay-verified", action="store_true", help="Reproduce the archived checksum without writing outputs")
    exclusive.add_argument("--replay-numeric", action="store_true", help="Check read-only replay against archived numbers within 1e-8")
    parser.add_argument("--rag", action="store_true", help="Run the optional local Qwen router")
    parser.add_argument("--rag-limit", type=int, default=250, help="Maximum number of questions sent to local Qwen")
    args = parser.parse_args()
    if not 1 <= args.rag_limit <= 250:
        parser.error("--rag-limit must be between 1 and 250")
    if args.verify:
        print(json.dumps(verify_submission(SUBMISSION), indent=2))
        return
    try:
        require_competition_inputs()
        if args.replay_verified or args.replay_numeric:
            print(json.dumps(replay_verified(portable=args.replay_numeric), indent=2))
            return
    except ValueError as error:
        parser.error(str(error))

    REPORTS.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    (ROOT / "cleaned_data").mkdir(exist_ok=True)
    questions = read_questions()
    cleaned, audit = clean_all(COMPETITION)
    for subject, df in cleaned.items():
        df.to_csv(ROOT / "cleaned_data" / (SUBJECTS[subject][0] + ".csv"), index=False)
    unified_csv(cleaned, RESULTS / "merged_data.csv")
    frames = prepare_frames(cleaned)
    add_cross_source_findings(frames, audit)
    audit.save(REPORTS)

    selectors = INITIAL
    if not args.initial:
        folds, metrics, selectors = validation(frames)
        folds.to_csv(REPORTS / "validation_folds.csv", index=False)
        metrics.to_csv(REPORTS / "model_comparison.csv", index=False)
        cleaning_impacts(COMPETITION, REPORTS, frames, metrics, selectors)
        print(metrics.loc[metrics.selected].to_string(index=False))

    estimates = predict_frames(frames, selectors, not args.initial)
    diagnostics = attach_predictions(questions, estimates)
    diagnostics["unit"] = diagnostics.subject.map({
        "S1": "PKR per month", "S2": "price per 100 face value", "S3": "percentage points",
        "S4": "PKR millions", "S5": "PKR millions",
    })
    diagnostics["routing"] = "structured"
    if args.rag:
        from src.rag import route_questions
        diagnostics = route_questions(ROOT, questions, estimates, diagnostics, limit=args.rag_limit)
    template_ids = pd.read_csv(COMPETITION / "submission_template.csv", dtype=str).question_id
    diagnostics = diagnostics.set_index("question_id").loc[template_ids].reset_index()
    report_name = "initial_diagnostics.csv" if args.initial else "prediction_diagnostics.csv"
    diagnostics.drop(columns="question").to_csv(REPORTS / report_name, index=False)
    output = HISTORY / "submission_initial.csv" if args.initial else SUBMISSION
    result = write_submission(diagnostics, output)
    if args.initial and not SUBMISSION.exists():
        write_submission(diagnostics, SUBMISSION)
    result["methods"] = selectors
    result["routing"] = diagnostics.routing.value_counts().to_dict()
    check_name = "initial_validation.json" if args.initial else "submission_validation.json"
    (REPORTS / check_name).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if not args.initial:
        update_delivery_reports(RESULTS, REPORTS, metrics, result)
    print(f"{output.relative_to(ROOT)}: {result}")


if __name__ == "__main__":
    main()
