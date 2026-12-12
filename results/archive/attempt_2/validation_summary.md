# Validation summary

| Subject | Selected method | Holdout rows | Pooled RMSE | Mean fold normalized RMSE |
|---|---|---:|---:|---:|
| S1 Loans | Contractual amortization rounded to paisa | 1,612 | 0.000 | 0.0000 |
| S2 Bonds | Discounted cash flows with as-of credit spreads | 301 | 0.411 | 0.0304 |
| S3 Stock returns | Ridge with trailing price, volatility, volume and lagged ratios | 900 | 7.300 | 0.8854 |
| S4 Revenue | 65% weighted log-revenue Ridge and 35% seasonal/boosting blend | 600 | 225.286 | 0.0821 |
| S5 Sector sales | Log-sales regression with sector trends, seasonality and shared macro effects | 576 | 281.619 | 0.1261 |

The mean of the five subject validation scores was **0.2248**.

Normalized RMSE uses the population standard deviation within each chronological holdout. Pooled RMSE combines errors across the holdout observations.

S4 historical scoring for USD reporters uses quarterly-average FX as a PKR proxy. S5 uses the bundled macro scenario. The competition test score is unavailable locally.

## Submission and local routing

The latest verified submission contains 250 finite answers in template order. Its routing diagnostics recorded local_qwen (250).

The most recent full CPU run accepted 250 of 250 routes. The other 0 used the structured fallback.

See [model comparison](../reports/model_comparison.csv), [fold scores](../reports/validation_folds.csv) and [FX sensitivity](../reports/fx_sensitivity.csv).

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

