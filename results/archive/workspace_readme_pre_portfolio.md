# Finance ML Challenge workspace

Run the implementation from this directory. The original competition files are kept separately in `finance-ml-challenge-participants-main/` and can be run on their own.

## Setup and run

```powershell
. .\configure_workspace.ps1
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe main.py --verify
```

The PowerShell setup sets project-local caches and temporary directories for the current shell. Use it before installing packages or starting the pipeline. The root can be moved to another volume and the environment recreated with the same commands.

To enable local routing, run the next commands from the same shell. The setup verifies and reuses the migrated model when present.

```powershell
.\setup_local_model.ps1
.\.venv\Scripts\python.exe main.py --rag
```

Use `--rag-limit 25` with `--rag` for a smaller routing check. `--initial` writes the quick baseline into the submission archive. Changing the numeric submission automatically preserves the previous verified CSV in that archive.

## Workspace layout

| Path | Contents |
|---|---|
| `finance-ml-challenge-participants-main/` | Original rules, starter, question/template CSVs and datasets |
| `src/` | Cleaning, models, diagnostics, routing and report generation |
| `cleaned_data/` | Five prepared datasets |
| `models/` | CPU runtime and local model weights |
| `cache/` | Downloads, dependency caches, temporary files and the migration snapshot |
| `.venv/` | Python environment |
| `reports/` | Audit, model comparisons, fold results, route and prediction diagnostics |
| `results/` | Submission, unified data, writeup, validation summary and archived submissions |

Start with the [submission](results/submission.csv), [competition writeup](results/writeup.md) and [validation summary](results/validation_summary.md).
