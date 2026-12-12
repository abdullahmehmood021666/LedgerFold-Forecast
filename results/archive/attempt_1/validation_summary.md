# Validation summary

| Subject | Selected method | Holdout rows | Pooled RMSE | Mean fold normalized RMSE |
|---|---|---:|---:|---:|
| S1 Loans | Contractual amortization rounded to paisa | 1,612 | 0.000 | 0.0000 |
| S2 Bonds | Discounted cash flows with as-of credit spreads | 301 | 0.411 | 0.0304 |
| S3 Stock returns | Ridge with trailing price, volatility, volume and lagged ratios | 900 | 7.300 | 0.8854 |
| S4 Revenue | 70% damped seasonal growth and 30% gradient boosting | 600 | 236.762 | 0.0870 |
| S5 Sector sales | Log-sales regression with sector trends, seasonality and shared macro effects | 576 | 281.619 | 0.1261 |

The mean of the five subject validation scores was **0.2258**.

Normalized RMSE uses the population standard deviation within each chronological holdout. Pooled RMSE combines errors across the holdout observations.

S4 historical scoring for USD reporters uses quarterly-average FX as a PKR proxy. S5 uses the bundled macro scenario. The competition test score is unavailable locally.

## Submission and local routing

The latest verified submission contains 250 finite answers in template order. Its routing diagnostics recorded local_qwen (250).

The most recent full CPU run accepted 250 of 250 routes. The other 0 used the structured fallback.

See [model comparison](../reports/model_comparison.csv), [fold scores](../reports/validation_folds.csv) and [FX sensitivity](../reports/fx_sensitivity.csv).
