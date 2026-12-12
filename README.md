# LedgerFold Forecast

**A reproducible financial forecasting pipeline for the Bahria University Tech Week Finance ML Challenge.** LedgerFold combines finance formulas, chronological model selection, and optional local language-model routing. The verified final run emitted 250 numeric answers across five subjects and achieved a mean historical normalized RMSE of **0.22390**.

## Competition and objectives

The competition provided five synthetic tables and 250 questions. The tasks covered loans, bonds, equity returns, company revenue, and sector sales. Optional language models had to run locally and stay below roughly 1.5 billion parameters. The pipeline targets accurate answers in the requested units, validation that respects information availability, and an auditable record of data repairs. [Organizer’s participant kit and rules](https://github.com/WaqasIshaque1/finance-ml-challenge-participants/tree/6a5e06a9917285b0f70bedf268ffe38997234bad)

## Architecture

```mermaid
flowchart LR
    Kit[Organizer kit] --> Audit[Input audit and cleaning]
    Audit --> Features[As-of feature assembly]
    Features --> Folds[Expanding historical holdouts]
    Folds --> Fit[Select and refit five engines]
    Audit --> Merged[Unified CSV]
    Kit --> Questions[Question and template IDs]
    Merged --> Route[Optional local Qwen router]
    Questions --> Route
    Route --> Fit
    Questions --> Output[Validate template order and numeric units]
    Fit --> Output
    Output --> CSV[Submission CSV]
```

| Subject | Selected engine | Answer unit |
|---|---|---|
| S1 Loans | Exact amortization from principal, rate, and recovered term | PKR per month |
| S2 Bonds | Discounted coupons and principal using benchmark yield plus an as-of, price-sensitivity-weighted rating spread | Quote per 100 face value |
| S3 Stock returns | Ridge regression with trailing returns, peer-relative momentum, and rolling factor exposures | Percentage points |
| S4 Revenue | 65% weighted log-revenue Ridge and 35% seasonal/gradient-boosting forecast | PKR millions |
| S5 Sector sales | Log-sales regression with sector trends, Fourier seasonality, and pooled macro effects | PKR millions |

The numeric path runs on CPU with Python, NumPy, pandas, SciPy, and scikit-learn. The optional router runs quantized Qwen2.5-0.5B-Instruct through llama.cpp on loopback. It retrieves typed fields from one unified CSV, selects from a fixed operation vocabulary, and sends the calculation to Python. A deterministic fallback handles rejected or unavailable model responses.

## Data and evaluation

- **Normalize inputs.** Reconcile issuer identifiers and mixed rate scales, recover invalid loan terms from contract dates, mask financial sentinels, and align credit ratings by observation date.
- **Respect the forecast origin.** Replace centered stock averages with trailing windows. Build peer factors from already-realized returns, lag statement ratios for S3, and evaluate sector sales in complete annual blocks.
- **Fit inside each fold.** Scalers, imputers, encoders, regressors, and spreads use training observations. Annual holdouts run from 2020 through 2023 for S1, S2, and S5. S3 uses six quarterly folds and a separate 2023Q4 confirmation. S4 uses four comparable Q1 holdouts.
- **Compare against simple alternatives.** The experiment record covers cash-flow formulas, naive seasonal and mean forecasts, Ridge and boosting, shrinkage, robustness checks, and the final blend and bias tests. [Experiments and audit findings](docs/experiments.md)

The published score divides each subject’s RMSE by the standard deviation of its actual answers, then averages the five scores equally. The historical benchmarks below use the population standard deviation within each chronological holdout and average those normalized errors by subject. Pooled RMSE is in that subject’s answer unit.

| Subject | Holdout rows | Pooled RMSE | Final historical NRMSE |
|---|---:|---:|---:|
| S1 Loans | 1,612 | 0.000 | 0.00000 |
| S2 Bonds | 301 | 0.411 | 0.03036 |
| S3 Stock returns | 900 | 7.263 | 0.88094 |
| S4 Revenue | 600 | 225.286 | 0.08205 |
| S5 Sector sales | 576 | 281.619 | 0.12612 |
| **Equal-weight mean** | | | **0.22390** |

The first attempt scored 0.22578 on the same historical basis. The final change improved stock returns on five of six primary folds and the 2023Q4 confirmation. The local routing run accepted all 250 operations. The final numeric replay matched the archived submission checksum. The private competition score and ranking are unavailable. [Benchmark manifest](docs/benchmark.json)

## Installation and exact replay

**Verified reference environment:** Windows x64 and CPython 3.10.11. The dependency versions are pinned. The unit tests use their own synthetic fixtures and can run without the organizer’s kit.

```powershell
git clone https://github.com/abdullahmehmood021666/ledgerfold-forecast.git
cd ledgerfold-forecast
git checkout --detach v1.0.0
. .\configure_workspace.ps1
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Obtain the kit directly from the organizer under its terms. Place the original files in `finance-ml-challenge-participants-main/` at the repository root. For an exact replay, preserve its bytes and checkout the recorded kit revision.

```powershell
git clone --config core.autocrlf=false https://github.com/WaqasIshaque1/finance-ml-challenge-participants.git finance-ml-challenge-participants-main
git -C finance-ml-challenge-participants-main checkout --detach 6a5e06a9917285b0f70bedf268ffe38997234bad
.\.venv\Scripts\python.exe main.py --replay-verified
```

`--replay-verified` checks the original file hashes and recomputes the selected forecasts in memory. It matches the canonical CSV SHA-256 from the manifest without writing a submission. A local submission, if present, stays byte-for-byte intact. The optional router is not needed for numeric replay.

| Command | Purpose |
|---|---|
| `python main.py` | Run historical model comparison and write reports, cleaned data, and a local submission |
| `python main.py --verify` | Check the local submission against the original question and template IDs |
| `python main.py --initial` | Reproduce the quick initial baseline |
| `python -m src.last_attempt_experiments` | Rerun the final challenger comparisons |
| `python -m src.adversarial_audit` | Extend the data audit after generating the local submission and unified CSV |

PowerShell’s cache setup keeps temporary and model-download files inside the workspace for the current shell. For the optional CPU router, run `.\setup_local_model.ps1` followed by `.\.venv\Scripts\python.exe main.py --rag --rag-limit 25` for a bounded check, or use `--rag` alone to route all 250 questions. The setup verifies pinned model and runtime archives. [Qwen GGUF release](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) · [llama.cpp CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b13170)

## Repository layout

| Path | Contents |
|---|---|
| `main.py` | Training, inference, submission validation, and read-only replay |
| `src/` | Cleaning, features, model engines, routing, experiments, and report generation |
| `docs/` | Public benchmark manifest and aggregate experiment evidence |
| `tests/` | Data-free unit checks |
| `.github/workflows/` | Data-free GitHub Actions checks |
| `configure_workspace.ps1`, `setup_local_model.ps1` | Windows cache and optional local routing setup |

The original kit, derived datasets, per-question diagnostics, exact submissions, rollback archives, and model weights are held locally. The participant kit has no stated redistribution license, and its published competition rules do not authorize redistribution of the submission artifacts. Aggregate metrics and original implementation code are included here. [Publication scope](docs/experiments.md#publication-scope)

## Technical lessons and limitations

A centered feature can directly encode the next observation even when the target column is absent. A row split can also put the same macro month on both sides of validation. Explicit availability rules mattered more than adding model complexity. Stock returns still dominate historical error. USD revenue validation relies on a quarterly FX proxy, and 11 of 12 forecast FX months exceed historical support. Future work can expand independent rolling-origin coverage, test prediction intervals, and measure cross-platform numerical reproducibility.

## Author

Maintained by [@abdullahmehmood021666](https://github.com/abdullahmehmood021666). Competition dataset and rules are credited to the [organizer’s participant kit](https://github.com/WaqasIshaque1/finance-ml-challenge-participants).
