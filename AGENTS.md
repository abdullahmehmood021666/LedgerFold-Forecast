# Project instructions for LedgerFold Forecast

## Architecture

- `main.py` owns the input contract, run modes, output ordering, and the read-only reference replay. Keep the CLI and local input/output paths compatible.
- `src/cleaning.py` handles data contracts and repairs. `src/engines.py` owns feature timing, holdouts, models, and numeric answer units. `src/rag.py` validates an allowlisted operation and leaves the calculation to Python.
- Keep learned preprocessing and target-derived estimates inside the training fold. Respect quarter/annual forecast origins and use observable dates for source joins.
- Keep local inference optional. Expose only typed, allowlisted fields to the loopback model process. Never send target fields or free-text analyst notes in retrieved context.

## Checks and experiment records

- Run `python -m pip check` and `python -m unittest discover -s tests -v` for code changes. Tests should use independent synthetic fixtures and stay runnable without the organizer kit.
- Run `python scripts/verify_artifacts.py` before releasing artifact changes. Refresh the manifest only after reviewing intended changes. The verifier rejects mismatches in the original participant files and the exact submission.
- With the original kit present, run `python main.py --replay-verified` before changing or releasing numeric paths. Use `python main.py --verify` for an existing submission. Keep `docs/benchmark.json` as the frozen competition reference.
- CI uses `python main.py --replay-numeric` to check portable replay against the exact archived file to an absolute tolerance of `1e-8`. Preserve strict checksum mode and report any non-exact replay.
- Compare experiments on matched chronological holdouts. Record preprocessing boundaries, date ranges, per-fold metrics, and any independent confirmation. Use public scores only as context.
- Preserve the exact competition submission, previous attempts, data, and per-question reports. When testing a changed pipeline, use an isolated workspace or the read-only replay. Report numerical drift explicitly.

## Documentation and release boundary

- Update the README, changelog, and public experiment notes when a stable workflow or metric changes. Document held-out limitations and FX assumptions.
- The organizer kit and reviewed post-event competition artifacts are eligible for this public repository. Preserve their byte-level line endings. Pre-release and score evidence must cite the organizer, and historical metrics must remain separate from official results.
- Keep caches, virtual environments, credentials, workstation-only metadata, regenerable runtime logs, and downloaded model/runtime binaries outside public history. Review staged content before publication.
- Use `main` for verified changes and separate branches for major experimental work. Tag stable public snapshots with annotated semantic versions. For authorized GitHub synchronization, verify both `origin/main` and the release tag against their local objects and check the public release contents.
