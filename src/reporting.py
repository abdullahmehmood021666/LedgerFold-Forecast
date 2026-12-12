"""Keep the final methodology and validation summary in sync with the latest outputs."""

import json

METHOD_NAMES = {
    "amortization": "Contractual amortization rounded to paisa",
    "spread_rating_asof_price_weighted": "Discounted cash flows with as-of credit spreads",
    "relative_factor_ridge": "Ridge with trailing returns, relative momentum and peer factors",
    "return_ridge_300": "Ridge with trailing price, volatility, volume and lagged ratios",
    "weighted_level_65": "65% weighted log-revenue Ridge and 35% seasonal/boosting blend",
    "seasonal_boosting_ensemble": "70% damped seasonal growth and 30% gradient boosting",
    "shared_log_macro": "Log-sales regression with sector trends, seasonality and shared macro effects",
}
SUBJECT_NAMES = {"S1": "Loans", "S2": "Bonds", "S3": "Stock returns", "S4": "Revenue", "S5": "Sector sales"}


def update_delivery_reports(results, reports, metrics, status):
    selected = metrics.loc[metrics.selected]
    table = [
        "| Subject | Selected method | Holdout rows | Pooled RMSE | Mean fold normalized RMSE |",
        "|---|---|---:|---:|---:|",
    ]
    for row in selected.itertuples(index=False):
        method = METHOD_NAMES.get(row.method, row.method)
        table.append(f"| {row.subject} {SUBJECT_NAMES[row.subject]} | {method} | {row.validation_rows:,} | "
                     f"{row.pooled_rmse:.3f} | {row.mean_nrmse:.4f} |")
    summary = f"The mean of the five subject validation scores was **{selected.mean_nrmse.mean():.4f}**."
    routing = reports / "rag_summary.json"
    if routing.exists():
        run = json.loads(routing.read_text(encoding="utf-8"))
        accepted = run["status_counts"].get("local_qwen", 0)
        attempted = run["questions_routed"]
        rag = (f"The most recent full CPU run accepted {accepted} of {attempted} routes. "
               f"The other {attempted - accepted} used the structured fallback.")
    else:
        rag = "A full local routing check has not run in this workspace."
    diagnostics = ", ".join(f"{key} ({value})" for key, value in status["routing"].items())
    notes = [
        "# Validation summary", "", *table, "", summary, "",
        "Normalized RMSE uses the population standard deviation within each chronological holdout. "
        "Pooled RMSE combines errors across the holdout observations.", "",
        "S4 historical scoring for USD reporters uses quarterly-average FX as a PKR proxy. "
        "S5 uses the bundled macro scenario. The [official final leaderboard](../docs/leaderboard.json) "
        "records the competition score separately from these historical folds.", "",
        "## Submission and local routing", "",
        f"The latest verified submission contains {status['finite_answers']} finite answers in template order. "
        f"Its routing diagnostics recorded {diagnostics}.", "", rag, "",
        "See [model comparison](../reports/model_comparison.csv), [fold scores](../reports/validation_folds.csv) "
        "and [FX sensitivity](../reports/fx_sensitivity.csv).",
        "",
    ]
    (results / "validation_summary.md").write_text("\n".join(notes), encoding="utf-8")

    writeup = results / "writeup.md"
    if not writeup.is_file():
        return
    source = writeup.read_text(encoding="utf-8")
    start = source.find("| Subject |")
    end = source.find(" Within each fold", start)
    if start >= 0 and end >= 0:
        source = source[:start] + "\n".join(table) + "\n\n" + summary + source[end:]
    opening = "<!-- routing-result -->"
    start = source.find(opening)
    end = source.find("<!-- /routing-result -->", start)
    if start >= 0 and end >= 0:
        source = source[:start] + opening + "\n" + rag + "\n" + source[end:]
    writeup.write_text(source, encoding="utf-8")
