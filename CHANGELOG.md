# Changelog

Version numbers follow Semantic Versioning. Dates record the public packaging milestone.

## [1.1.0] - 2026-12-12

- Published the original competition kit, cleaned tables, unified CSV, release submission, experiment reports, and rollback records after the event.
- Verified the official final private result of 10th of 21 with a displayed score of 0.1775. Added separate official and historical comparisons.
- Added a byte-level artifact manifest and cross-runner numerical replay for all 250 predictions. Strict checksum replay is retained for exact reference verification. The original submission and v1.0.0 tag retain their existing checksums and objects.
- Renamed the existing GitHub repository to LedgerFold-Forecast and updated its canonical links.

## [1.0.0] - 2026-12-12

- Published the original LedgerFold Forecast implementation, comprising five subject-specific numeric engines and an optional CPU-only Qwen router.
- Documented the competition methods, chronological holdouts, audit findings, and verified historical results.
- Added a read-only benchmark replay that checks the original inputs and reproduces the archived 250-answer CSV checksum.
- Added data-free tests and a Windows GitHub Actions workflow. Supported validation report generation on a clean workspace.
- Defined the public file boundary while preserving the original competition deliverables and experiments in the local workspace.

[1.1.0]: https://github.com/abdullahmehmood021666/LedgerFold-Forecast/releases/tag/v1.1.0
[1.0.0]: https://github.com/abdullahmehmood021666/LedgerFold-Forecast/releases/tag/v1.0.0
