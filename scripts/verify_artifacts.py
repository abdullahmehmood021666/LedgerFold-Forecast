"""Verify shipped competition data and development snapshots by SHA-256."""

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "artifact-manifest.json"
FOLDERS = ("finance-ml-challenge-participants-main", "cleaned_data", "reports", "results")
TRANSIENT_DIRECTORIES = {".git", "__pycache__", ".pytest_cache"}
TRANSIENT_SUFFIXES = {".log", ".pyc", ".pyo", ".tmp", ".part"}


def inventory():
    entries = {}
    for folder in FOLDERS:
        for file in sorted((ROOT / folder).rglob("*")):
            relative = file.relative_to(ROOT)
            if TRANSIENT_DIRECTORIES.intersection(relative.parts):
                continue
            if not file.is_file() or file.suffix.lower() in TRANSIENT_SUFFIXES:
                continue
            data = file.read_bytes()
            entries[relative.as_posix()] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return entries


def check_frozen_reference(entries):
    reference = json.loads((ROOT / "docs" / "benchmark.json").read_text(encoding="utf-8"))
    inputs = reference["participant_kit"]["sha256"]
    for name, expected in inputs.items():
        path = f"{FOLDERS[0]}/{name}"
        if entries.get(path, {}).get("sha256") != expected:
            raise SystemExit(f"Original participant file checksum mismatch: {path}")
    final_hash = reference["verified_submission"]["sha256"]
    for path in ("results/submission.csv", "results/archive/submission_verified_before_last_check.csv"):
        if entries.get(path, {}).get("sha256") != final_hash:
            raise SystemExit(f"Verified submission checksum mismatch: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Record an intentionally updated artifact snapshot")
    args = parser.parse_args()
    actual = inventory()
    check_frozen_reference(actual)
    if args.write:
        MANIFEST.write_text(json.dumps(actual, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    else:
        expected = json.loads(MANIFEST.read_text(encoding="utf-8"))
        changed = sorted(path for path in actual.keys() | expected.keys() if actual.get(path) != expected.get(path))
        if changed:
            raise SystemExit("Missing, altered, or unlisted competition artifacts:\n" + "\n".join(changed))
    print(f"Verified {len(actual)} artifacts ({sum(item['bytes'] for item in actual.values()):,} bytes).")


if __name__ == "__main__":
    main()
