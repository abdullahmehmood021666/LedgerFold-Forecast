# Experiments and data audit

LedgerFold Forecast was built for the Bahria University Tech Week Finance ML Challenge. The benchmark contains five separate prediction objectives. This report summarizes development decisions and aggregate evidence. The [manifest](benchmark.json) records the final selected methods and the original kit revision.

## Model development

| Subject | Alternatives examined | Decision |
|---|---|---|
| S1 | Zero- and positive-rate formulas, unrounded payments, Ridge residuals, and a supplied KNN starter | Preserve contractual amortization rounded to paisa. It reproduced all 2,400 labeled loans. |
| S2 | Benchmark yield only, rating spreads, alternative cash-flow schedules, Ridge residuals, and boosting | Reconcile observable issuer ratings and calibrate spreads with price sensitivity. Keep quotes per 100 face value. |
| S3 | Shrunk mean forecasts, autoregression, Ridge, boosting, company shrinkage, robust Huber features, blends, and residual corrections | Add trailing peer-relative returns, cross-sectional momentum, and rolling market/sector exposure to the Ridge incumbent. The final blend and bias checks favored the selected model. |
| S4 | Seasonal naive, damped growth, log-linear and regularized models, gradient boosting, FX variants, and forecast blends | Blend weighted log-revenue Ridge with the seasonal/boosting forecast. Weighting emphasizes normalized PKR revenue size and the four-quarter level anchor reduces short-run noise. |
| S5 | Seasonal naive, additive and log-scale models, shrinkage for sector macro coefficients, and recent-residual corrections | Retain the log-sales regression. Small challenger gains did not persist across annual holdouts. |

S1 uses the monthly rate `annual_rate_pct / 1200` and the contract month count. S2 discounts coupon-period cash flows using observable benchmark yield and a rating-specific spread derived from historical prices. The return target is `100 * (next_close / current_close - 1)`. The final equity features use trailing prices and statement ratios lagged one quarter. S4 predictions stay in reporting currency through model fitting and convert USD reporters to PKR millions at the forecast boundary. The S5 production model uses the provided macro scenario, without an actual-sales lag that would require already knowing months inside the forecast year.

## Verified historical development

| Milestone | S3 NRMSE | S4 NRMSE | Five-subject mean NRMSE |
|---|---:|---:|---:|
| Attempt 1 | 0.88543 | 0.08697 | 0.22578 |
| Attempt 2 | 0.88543 | 0.08205 | 0.22479 |
| Final verified candidate | 0.88094 | 0.08205 | 0.22390 |

The final S3 candidate lowered the Q1 mean from 0.89920 to 0.89427 and the separate 2023Q4 confirmation from 0.87806 to 0.87606. S4 pooled RMSE fell from 236.762 to 225.286 PKR millions. No further correction was adopted: stock primary NRMSE was 0.88145 for the final blend and 0.88615 after bias correction, and revenue NRMSE was 0.08251 and 0.08313, respectively. The final scores are historical holdout measurements. Model selection used the same primary folds, while the S3 2023Q4 check was reported separately.

## Selected audit evidence

The final local audit counted 20 distinct findings: 18 data traps or leakage and validation hazards, plus two observed coverage hazards. Counts group repeat observations of the same mechanism.

| Mechanism | Aggregate evidence | Treatment |
|---|---|---|
| Mixed rate scales and invalid terms | 387 loan rates, 126 bond coupons, and 117 loan term sentinels | Normalize units and recover terms using contract dates. |
| Direct loan label proxy | Annual debt service equals 12 times the payment across all 2,400 labeled loans | Exclude the proxy and use contractual cash flows. |
| Pre-split preprocessing | Company target means and scaling were fit before the starter's split | Omit target proxies and fit learned transforms on training folds. |
| Centered stock aggregation | 3,450 rows include future closes. A boundary diagnostic recovered all 150 next closes within approximately PKR 0.003 | Recompute a trailing mean and keep the diagnostic out of predictors. |
| Stale issuer ratings | 48 of 99 documented disagreements warranted replacement. March-only historical NRMSE was 0.07506 with raw ratings and 0.02849 with the selected method | Reconcile only observable ratings by effective date. |
| Financial sentinels and inconsistent balance sheets | 68 revenue sentinels, 133 income sentinels, and 89 false zero-debt observations | Recover aligned revenue and the synthetic accounting identity where supported. Mask unresolved fields. |
| Forecast validation overlap | An illustrative random row split shared training months for all 173 held-out sales rows. A one-month actual-sales lag would cross the origin on 528 annual holdout rows | Hold out complete forecast years and exclude short actual-sales lags. |
| Untrusted notes and historical labels | Six instruction-like notes. The unified data includes historical targets for analysis | Omit analyst notes and expose only allowlisted context fields to the optional router. |
| Coverage shifts | All 150 forecast bonds are March-dated. Forecast FX exceeds historical support in 11 of 12 months | Check season-matched bond evidence and report macro extrapolation. |

S4 has no independent PKR historical labels for USD filers. Quarter-average USD/PKR is a documented proxy. Statement publication dates and the evaluation service's exact FX convention are unavailable. The [numbered data-trap inventory](../results/data_traps.txt) gives the full evidence.

## Official result and publication scope

Anonymous placed 10th of 21 on the official final private leaderboard with a displayed score of 0.1775. First place scored 0.1612, a displayed gap of 0.0163 or 10.11%. The organizer uses a 35-question private holdout per subject and the Anonymous row displays a −9% write-up adjustment. Historical holdout errors above use training-era time splits without that adjustment. [Organizer leaderboard](https://aws-sbgbu.com/events/tech-week/submissions)

Release 1.1.0 includes the organizer kit and competition artifacts with post-event publication permission. Model weights and runtime binaries come from their own distributors. [Artifact inventory](artifacts.md) · [Pinned upstream kit](https://github.com/WaqasIshaque1/finance-ml-challenge-participants/tree/6a5e06a9917285b0f70bedf268ffe38997234bad)
