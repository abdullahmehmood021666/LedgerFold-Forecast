# Validation summary

| Subject | Selected method | Holdout rows | Pooled RMSE | Mean fold normalized RMSE |
|---|---|---:|---:|---:|
| S1 Loans | Contractual amortization rounded to paisa | 1,612 | 0.000 | 0.0000 |
| S2 Bonds | Discounted cash flows with as-of credit spreads | 301 | 0.411 | 0.0304 |
| S3 Stock returns | Ridge with trailing returns, relative momentum and peer factors | 900 | 7.263 | 0.8809 |
| S4 Revenue | 65% weighted log-revenue Ridge and 35% seasonal/boosting blend | 600 | 225.286 | 0.0821 |
| S5 Sector sales | Log-sales regression with sector trends, seasonality and shared macro effects | 576 | 281.619 | 0.1261 |

The mean of the five subject validation scores was **0.2239**.

Normalized RMSE uses the population standard deviation within each chronological holdout. Pooled RMSE combines errors across the holdout observations.

S4 historical scoring for USD reporters uses quarterly-average FX as a PKR proxy. S5 uses the bundled macro scenario.

## Official private leaderboard

Anonymous ranked 10th of 21 with a displayed final score of 0.1775. First place scored 0.1612, a gap of 0.0163 or 10.11%. The organizer uses 35 private questions per subject and displays a −9% write-up adjustment for Anonymous. The chronological validation above uses training-era data and includes no write-up adjustment. [Organizer leaderboard](https://aws-sbgbu.com/events/tech-week/submissions)

## Submission and local routing

The latest verified submission contains 250 finite answers in template order. Its routing diagnostics recorded local_qwen (250).

The most recent full CPU run accepted 250 of 250 routes. The other 0 used the structured fallback.

See [model comparison](../reports/model_comparison.csv), [fold scores](../reports/validation_folds.csv) and [FX sensitivity](../reports/fx_sensitivity.csv).

## Last-attempt selection and independent audit

| Subject | Attempt 2 normalized RMSE | Final normalized RMSE | Changed answers |
|---|---:|---:|---:|
| S1 | 0.00000 | 0.00000 | 0 |
| S2 | 0.03036 | 0.03036 | 0 |
| S3 | 0.88543 | 0.88094 | 50 |
| S4 | 0.08205 | 0.08205 | 0 |
| S5 | 0.12612 | 0.12612 | 0 |
| Overall mean | 0.22479 | 0.22390 | 50 |

The final stock model retains Ridge regularization and adds relative returns against sector peers excluding self, cross-sectional momentum ranks, historical company return means, and trailing eight-quarter market and sector exposures. The added price features use closes realized by the forecast origin. Existing financial ratios remain lagged by one quarter. The new model won five of six primary folds and the reserved 2023Q4 confirmation. Q1 mean normalized RMSE moved from 0.89920 to 0.89427; 2023Q4 confirmation moved from 0.87806 to 0.87606. This supports the feature block jointly. It does not isolate an individual factor's causal effect.

S1, S2, S4 and S5 retain attempt 2's answers. The smallest S4 bias adjustment and S5 ensemble improvements were below 0.00006 normalized RMSE and did not justify a new forecast. The 250 earlier local Qwen routes were checked against the final numeric engines without another inference run. The public leaderboard was used only as context.

Independent review established the precise extent of quote denomination, serial-cohort separation, repeated monthly macro context and short-lag validation risk. The penultimate-quarter experiment showed that the centered stock average directly exposes the next close. The second text scan found the same six flagged notes, and all 3,600 stock-to-statement sector matches agreed. Availability of official statement publication dates and the evaluator's FX convention remain unverified. The 2024 macro exchange-rate range is a measured distribution shift.

Matched March-quarter bond check. On 64 historical March-dated bonds across 2020–2023, mean normalized RMSE moved from 0.07506 with the raw bond rating to 0.02849 with the existing as-of, price-weighted rating method. It improved three of four March folds and was effectively flat in 2021. This checks the narrower season represented by all 150 test bonds.

[Holdout comparisons](../reports/last_attempt_holdouts.csv) · [Audit details](../reports/audit.md#independent-adversarial-review) · [Machine-readable evidence](../reports/adversarial_audit.json) · [Data traps](data_traps.txt)

## Final verification and distinct trap count

The final check retained the verified candidate. Stock NRMSE was 0.88094 versus 0.88145 for the blend and 0.88615 with past-fold bias correction. Revenue was 0.08205 versus 0.08251 and 0.08313. Bias corrections used only residuals from earlier completed historical folds. Overall historical normalized RMSE fell from 0.22578 in attempt 1 to 0.22390, an absolute improvement of 0.00188.

The deduplicated inventory contains **20 distinct findings: 18 data traps or leakage/validation safeguards and 2 measured coverage hazards**. Counts combine repeat observations of the same mechanism and exclude unverified assumptions and negative checks. See [numbered trap evidence](data_traps.txt), [structured inventory](../reports/distinct_trap_inventory.json) and [final holdout check](../reports/final_bounded_bias_check.csv).
