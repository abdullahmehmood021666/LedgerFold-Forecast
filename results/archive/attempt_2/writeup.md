# Finance ML Challenge

The solution answers 250 questions across five subjects. It uses the five bundled datasets, fits separate engines by subject, and retains the submission template’s question order. All original inputs were preserved. The held-out competition score is unavailable locally.

## Data issues and repairs

| Finding | Records | Treatment |
|---|---:|---|
| Company IDs outside the canonical format | 535 loans, 520 bonds, 3,600 stock rows, 455 statement rows | Trim and map numeric variants to `PK-NNNN` before joining. |
| Interest and coupon rates stored as fractions | 387 loans, 126 bonds | Convert the separated fraction clusters to percentage points. |
| Invalid loan terms | 117 | Recover calendar-month terms from matching contract dates. |
| Annual debt service exposing payment | 2,400 labeled loans | Drop the field, which equals 12 times the historical payment. |
| Centered stock moving average | 3,600 stock rows, including 3,450 with a following close | Recompute a trailing window ending at the observation quarter. |
| Statement revenue and net income sentinels | 68 revenue, 133 net income | Recover 67 revenues using the preceding row’s already-realized, same-currency target. Keep the remaining revenue and sentinel income values missing. |
| Missing input markers | 142 loan collateral, 129 statement COGS, 73 statement equity | Parse as missing. Retain genuine zeros where supported. |
| Inconsistent synthetic balance sheets | 89 zero-debt rows with large positive residuals | Recover debt from assets less equity, supported by 3,438 reconciled positive-debt rows. Recover 72 missing equities. Leave one underdetermined debt/equity pair missing. |
| Conflicting bond and statement ratings | 99 bonds, of which 48 carry older ratings | Reconcile only when the statement is observable at the bond date and has the fresher rating. |
| USD reporting units | 552 statement rows across 23 companies | Use bundled quarterly-average USD/PKR for conversion to PKR millions. |
| Instruction-like analyst notes | 6 | Remove the analyst-note column from model features and unified retrieval data. |

The audit found zero exact duplicates, zero canonical-key conflicts and zero invalid observation periods. It verified stock and revenue label alignment and audited expected test blanks separately from missing historical values. The stock discontinuity screen found no quarterly move of 40% or more. Loan collateral zeros were retained and have no impact on contractual payment. The starter’s company target means include held-out and self-labels, and its scaler is fit before the split. Both issues affect the full 2,400-row labeled loan sample.

Across 336 historically fraction-coded loans, rate normalization reduced payment RMSE from PKR 120,140.28 to zero when durations were correctly specified. Across 101 historically invalid terms, exact date recovery reduced RMSE from PKR 615,559.15 under an early-history median-term substitute to zero. The as-of bond spread calibration reduced pooled pricing error from 0.999 to 0.411 per 100 face value. See [audit](../reports/audit.md), [cleaning log](../reports/cleaning_log.json) and [paired comparisons](../reports/cleaning_impact.csv) for definitions and examples.

## Models and validation

| Subject | Selected method | Holdout rows | Pooled RMSE | Mean fold normalized RMSE |
|---|---|---:|---:|---:|
| S1 Loans | Contractual amortization rounded to paisa | 1,612 | 0.000 | 0.0000 |
| S2 Bonds | Discounted cash flows with as-of credit spreads | 301 | 0.411 | 0.0304 |
| S3 Stock returns | Ridge with trailing price, volatility, volume and lagged ratios | 900 | 7.300 | 0.8854 |
| S4 Revenue | 65% weighted log-revenue Ridge and 35% seasonal/boosting blend | 600 | 225.286 | 0.0821 |
| S5 Sector sales | Log-sales regression with sector trends, seasonality and shared macro effects | 576 | 281.619 | 0.1261 |

The mean of the five subject validation scores was **0.2248**. Within each fold, normalized RMSE uses the population standard deviation of the held-out actual values. The model comparison averages those fold scores and reports RMSE pooled across observations. S1, S2 and S5 hold out each full year from 2020 through 2023 with expanding training history. S3 uses six expanding quarter origins, including four Q1 forecasts. S4 uses four Q1 holdouts. Model comparisons share the same holdouts, so the reported scores also reflect method selection.

Each scaler, imputer, encoder and fitted spread uses training rows only. S3 uses trailing prices and lags statement features by one quarter. S4 predictors use historical growth, seasonality and financial ratios. S5’s annual forecasts use bundled macro scenarios, and lag-based candidates use sales from at least twelve months earlier. Candidate comparisons include mean forecasts, seasonal naive forecasts, Ridge, gradient boosting and formula variants where applicable. Per-fold results and all candidates are in [validation folds](../reports/validation_folds.csv) and [model comparison](../reports/model_comparison.csv).

A post-migration stock-return check compared recent-weighted training, a blend with recent-weighted predictions and shrunk company residuals against the selected Ridge model. All three alternatives scored worse overall and on Q1-only folds, so the selected Ridge model was retained. See [stock follow-up folds](../reports/s3_followup_check.csv).

The competition bundle provides revenue labels in each filer’s reporting currency. The S4 historical PKR values for USD filers are therefore evaluation proxies based on quarterly-average FX. The final Q1 conversion uses 244.2933 PKR/USD, the mean of the three bundled months. The [FX sensitivity report](../reports/fx_sensitivity.csv) compares end-of-quarter and prior-quarter rates against that explicit average-rate proxy. There is no independently supplied PKR label for those same filings.

## Local retrieval and question interpretation

`merged_data.csv` stacks the cleaned datasets under subject, entity ID, source and observation period. Pandas selects a record by subject and entity, with the requested month for S5 or the preceding quarter for S3 and S4. The router uses Qwen2.5-0.5B-Instruct Q4_K_M through CPU-only llama.cpp. It interprets the requested calculation using a constrained vocabulary and uses retrieved fields to decide such cases as USD versus PKR reporting and zero versus nonzero loan rates. Python checks the operation against the retrieved record and structured question, applies the validated numerical engine, and falls back to structured routing for invalid or unavailable model output. Prompts exclude historical targets and analyst notes. The process listens on loopback during inference.

<!-- routing-result -->
The most recent full CPU run accepted 250 of 250 routes. The other 0 used the structured fallback.
<!-- /routing-result -->

Local routing results are recorded per question in [rag_routes.csv](../reports/rag_routes.csv) and summarized in [rag_summary.json](../reports/rag_summary.json). Model and runtime releases are pinned and downloaded with integrity checks. [Official Qwen GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) · [llama.cpp CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b13170)

## Final optimization sprint

Attempt 1 is archived with its validation reports and writeup. The final candidate changes 50 S4 answers. The other 200 predictions match attempt 1 byte for byte.

| Historical comparison | Attempt 1 | Final |
|---|---:|---:|
| All-subject mean normalized RMSE | 0.22578 | 0.22479 |
| S4 Q1 mean normalized RMSE | 0.08697 | 0.08205 |
| S4 Q1 pooled RMSE, PKR millions | 236.762 | 225.286 |
| S4 non-Q1 mean normalized RMSE across nine holdouts | 0.07486 | 0.07300 |
| S5 annual mean normalized RMSE | 0.12612 | 0.12612 |

S4 combines 65% weighted log-revenue Ridge and 35% of the attempt-1 seasonal/boosting forecast. The Ridge forecast uses the geometric mean of the most recent four observed quarters as its anchor. It fits next-quarter log growth around that anchor using lagged revenue ratios, company and sector effects, season interactions and financial ratios. Training weights use squared PKR-equivalent revenue, with clipping, to align the fit more closely with errors in amount units. The selected blend improved the first three Q1 folds. The latest Q1 fold was effectively flat. The non-Q1 folds are a transfer check for model selection.

For USD filers, historical weights and evaluation use bundled quarter-average exchange rates. PKR figures for these rows are proxy targets. On the same four Q1 folds, the selected model lowered the mean USD-only proxy RMSE from 200.12 to 190.73 PKR millions. Quarter-end and prior-quarter conversion were checked against the same proxy and cannot independently establish the competition's conversion convention. The final submission keeps quarter-average FX.

S5 retained the log-sales model. The best tested alternative, an absolute-scale Ridge blend, scored 0.12581 but lost on two of four annual holdouts. Sector-specific macro slopes, extra Fourier terms, varying seasonal amplitude, and recent-residual corrections did not show consistent improvement.

The previous 250 verified local Qwen routes were reused. The sprint rechecked every operation against its retrieved record and its updated Python result. The submitted values were selected on historical holdouts. See [paired scores](../reports/sprint_selected_comparison.csv), [forecast holdouts](../reports/sprint_holdouts.csv), [revenue transfer](../reports/sprint_revenue_transfer.csv), [FX sensitivity](../reports/sprint_fx_assumptions.csv) and [data traps](data_traps.txt).

## Reproduce on Windows

Run from the workspace root. The original competition inputs live in the adjacent competition subdirectory. This solution was exercised with Python 3.10 on Windows x64.

```powershell
. .\configure_workspace.ps1
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --initial
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe main.py --verify
```

`--initial` writes `results/archive/submission_initial.csv`. The default run compares engines and generates `results/submission.csv` and supporting reports. To enable and reproduce the optional local interpretation step, run the following commands. The first command is needed once per installation and checks the GGUF hash again when run.

```powershell
.\setup_local_model.ps1
.\.venv\Scripts\python.exe main.py --rag
.\.venv\Scripts\python.exe main.py --verify
```

`--rag-limit 10` provides a per-subject smoke run when used with `--rag`. Start from `submission.csv` for the competition and include the Python sources, requirements, this writeup and unified data. The verified local artifacts include 250 numeric answers, diagnostics and an independent template-order check.

