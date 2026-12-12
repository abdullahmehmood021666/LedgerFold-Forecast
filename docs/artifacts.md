# Artifact inventory

Release 1.1.0 publishes the competition package and the project's development artifacts with post-event publication permission confirmed by the maintainer. The 11 original files are attributed to the organizer and match the source revision byte for byte. The upstream project has no declared general-purpose license. This release makes no additional licensing claim for organizer materials. [Organizer's pinned participant kit](https://github.com/WaqasIshaque1/finance-ml-challenge-participants/tree/6a5e06a9917285b0f70bedf268ffe38997234bad)

## Inputs and cleaned data

| Original CSV | Rows | Role and target |
|---|---:|---|
| `loans.csv` | 2,700 | Loan contract terms and monthly payment in PKR |
| `bonds.csv` | 600 | Bond terms, as-of credit rating and price per 100 face value |
| `stock_prices.csv` | 3,600 | Company-quarter prices and following-quarter return in percentage points |
| `fundamentals.csv` | 3,600 | Company-quarter statements and following-quarter revenue in reporting-currency millions |
| `macro_sector_sales.csv` | 1,008 | Sector-month macro scenario and sales in PKR millions |

The organizer also supplies the 250 questions, their submission template, its dictionary, rules, lecture links and starter script. Forecast targets are intentionally blank in the organizer files. The [cleaned tables](../cleaned_data/) retain the same row counts. They normalize identifiers, rates and missing values, repair supported values, and preserve chronological boundaries.

## Results and reports

| Artifact | Contents |
|---|---|
| [Final submission](../results/submission.csv) | Verified 250 rows in template order. Its original CSV bytes are preserved. |
| [Unified table](../results/merged_data.csv) | 11,508 records across all five cleaned datasets for structured retrieval. Historical target columns are excluded from model prompts. |
| [Final writeup](../results/writeup.md), [validation summary](../results/validation_summary.md), [data traps](../results/data_traps.txt) | Final findings, official result, historical fold metrics and audit evidence |
| [Validation reports](../reports/) | Training-era fold results, per-question diagnostics, cleaning audits, FX sensitivity, RAG decisions and experimental comparisons |
| [Rollback archive](../results/archive/) | Exact previous CSVs, reports, writeups and the source snapshots that were retained |
| [Official scoreboard record](leaderboard.json) | Verified displayed rank and scores with source attribution. Other entrants' identities are omitted. |
| [Manifest](artifact-manifest.json) | Byte sizes and SHA-256 hashes for the four artifact directories |

Three migration inventories omit the workstation destination path. The original versions are retained in the maintainer's ignored cache. The three llama.cpp server logs are also retained locally. The route reports and run summaries contain the usable inference results. Python caches, local environments, temporary files, and downloaded dependencies stay out of Git.

## Restoring optional local routing

On Windows x64, run the root `setup_local_model.ps1` script after configuring the workspace. It restores the upstream Qwen2.5-0.5B-Instruct Q4_K_M GGUF and llama.cpp b13170 CPU runtime and checks the published version's pinned SHA-256 values before installation. The GGUF is 491,400,032 bytes, exceeding the normal 100 MiB GitHub file limit. The 67,541,277-byte extracted runtime is a restorable dependency. Neither is required for numeric replay. There is no LFS or paid storage requirement. [Qwen model and Apache-2.0 license](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) · [llama.cpp MIT license](https://github.com/ggml-org/llama.cpp/blob/b13170/LICENSE) · [GitHub file limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github#file-size-limits)

Optional restoration requires those upstream files and a supported CPU. The release pipeline validates numeric outputs without them.

## Reproducing the chart

Run `python scripts/plot_performance.py` with Matplotlib 3.10.7 available. It reads the verified leaderboard record and the existing historical validation reports. Matplotlib is optional and separate from the pinned numeric environment.
