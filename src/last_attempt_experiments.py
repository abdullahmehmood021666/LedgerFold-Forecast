"""Focused final-attempt experiments on expanding historical holdouts."""

import numpy as np
import pandas as pd
from sklearn.linear_model import HuberRegressor, Ridge
from sklearn.preprocessing import StandardScaler

from main import COMPETITION, REPORTS
from src.cleaning import SUBJECTS, clean_all
from src.engines import (
    actual_values, bond_candidates, currency_factor, fold_masks, implied_spreads,
    prepare_frames, price_rows, regressor, revenue_candidates, rmse, sales_candidates,
    stock_candidates,
)

CURRENT = {"S2": "spread_rating_asof_price_weighted", "S3": "return_ridge_300",
           "S4": "weighted_level_65", "S5": "shared_log_macro"}


def stock_alternatives(train, test, incumbent):
    cols = ["return_1q", "momentum_4q", "volatility_4q", "mean_return_4q", "sma_gap", "log_volume",
            "log_close", "volume_ratio", "debt_ratio_lag", "margin_lag", "rev_growth_lag",
            "sector_last_return", "market_last_return"]
    factors = ["relative_return", "momentum_rank", "relative_rank", "mean_history",
               "exposure_market_peers", "exposure_sector_peers", "interaction_market_peers",
               "interaction_sector_peers"]
    cats = ["sector", "next_season"]
    target = train.next_q_return_pct
    results = {}
    for name, features, groups, alpha in [
        ("relative_factor_ridge", cols + factors, cats, 300),
        ("partially_pooled_factors", cols + factors, cats + ["company_id"], 120),
        ("nonlinear_factor_ridge", cols + factors + ["fat_tail", "risk_momentum", "financial_momentum"], cats, 300),
    ]:
        model = regressor(features, groups, alpha=alpha).fit(train, target)
        results[name] = model.predict(test)
    x = cols + factors
    pipeline = regressor(x, cats, alpha=300)
    transform = pipeline.steps[0][1]
    huber = HuberRegressor(alpha=10, epsilon=1.65, max_iter=240)
    huber.fit(transform.fit_transform(train), target)
    results["robust_huber_factors"] = huber.predict(transform.transform(test))
    simple = regressor(["return_1q", "return_lag2", "mean_history", "relative_return", "log_close"],
                       ["sector"], alpha=180)
    results["lagged_return_and_drift"] = simple.fit(train, target).predict(test)
    results["return_factor_blend"] = .5 * incumbent + .5 * results["relative_factor_ridge"]
    results["return_huber_blend"] = .65 * incumbent + .35 * results["robust_huber_factors"]
    return results


def revenue_alternatives(train, test, incumbent):
    train = train.loc[train.revenue.gt(0) & train.revenue_lag3.gt(0)].copy()
    test = test.copy()
    for panel in (train, test):
        panel["annual_recent"] = panel.growth_4q
        panel["season_sector"] = panel.season + "_" + panel.sector
        panel["season_currency"] = panel.season + "_" + panel.currency
        panel["qtrend"] = np.log(panel.revenue / panel.revenue_lag2)
        panel["prev_change"] = np.log(panel.revenue_lag1 / panel.revenue_lag2)
        panel["level"] = panel.revenue_lag3.fillna(panel.revenue)
    response = np.log(train.rev_next_q / train.level)
    scale = train.revenue * currency_factor(train, "next_fx_mean")
    weights = np.square(scale / scale.median()).clip(.03, 75)
    cols = ["annual_recent", "growth_pkr_4q", "growth_1q", "growth_pkr_1q", "qtrend", "prev_change",
            "asset_growth", "asset_turnover", "log_revenue_pkr", "cogs_ratio", "margin"]
    model = regressor(cols, ["season_sector", "season_currency", "company_id"], alpha=60)
    model.fit(train, response, ridge__sample_weight=weights)
    correction = model.predict(test).clip(-.4, .48)
    residual = response - model.predict(train)
    smearing = float(np.clip(np.average(np.exp(residual), weights=weights), .988, 1.015))
    seasonal = test.level.to_numpy() * np.exp(correction) * smearing
    return {"pooled_log_annual": seasonal, "annual_incumbent_blend": .35 * seasonal + .65 * incumbent,
            "conservative_smearing": incumbent * np.sqrt(smearing)}


def sales_alternatives(train, test, incumbent):
    sectors = sorted(train.sector.unique())
    columns = ["usd_pkr", "policy_rate_pct", "cpi_yoy_pct"]
    center = train[columns].mean().to_numpy()
    spread = train[columns].std(ddof=0).to_numpy()

    def matrix(panel, interactions, curvature):
        membership = pd.get_dummies(panel.sector).reindex(columns=sectors, fill_value=0).to_numpy(float)
        trend = panel.trend.to_numpy()[:, None]
        cycle = panel[["sin1", "cos1"]].to_numpy()
        macro = (panel[columns].to_numpy() - center) / spread
        parts = [20 * membership, membership * trend, *(membership * col[:, None] for col in cycle.T), macro]
        if interactions:
            parts.extend(.16 * membership * col[:, None] for col in macro.T)
        if curvature:
            parts.extend([.12 * trend ** 2, *(membership * trend * col[:, None] * .10 for col in cycle.T)])
        return np.column_stack(parts)

    target = train.sales_pkr_m.to_numpy()
    scales = train.groupby("sector").sales_pkr_m.mean()
    train_scale = train.sector.map(scales).to_numpy()
    test_scale = test.sector.map(scales).to_numpy()
    results = {}
    for mode, varying, curvature in [("real", True, False), ("fx", True, False),
                                      ("normalized", True, True), ("log", True, True)]:
        # The first two specifications separate a common scenario adjustment from sector trends.
        if mode == "real":
            norm_train = train_scale * (1 + train.cpi_yoy_pct.to_numpy()/100)
            norm_test = test_scale * (1 + test.cpi_yoy_pct.to_numpy()/100)
        elif mode == "fx":
            norm_train, norm_test = train_scale * train.usd_pkr.to_numpy(), test_scale * test.usd_pkr.to_numpy()
        else:
            norm_train, norm_test = train_scale, test_scale
        x, z = matrix(train, varying, curvature), matrix(test, varying, curvature)
        fit = np.log(target / norm_train) if mode == "log" else target / norm_train
        guess = Ridge(alpha=.6).fit(x, fit).predict(z)
        forecast = (np.exp(guess) if mode == "log" else guess) * norm_test
        results[f"sales_{mode}_structural"] = forecast
        results[f"sales_{mode}_blend"] = .35 * forecast + .65 * incumbent
    return results


def bond_alternatives(train, test, incumbent):
    premium = implied_spreads(train, "fractional")
    ratings = train.rating_reconciled
    by_rating = premium.groupby(ratings).mean()
    level_train = ratings.map(by_rating).fillna(premium.mean())
    level_test = test.rating_reconciled.map(by_rating).fillna(premium.mean())
    geometry = ["years_to_maturity", "coupon_freq", "coupon_rate", "benchmark_yield_pct"]
    model = regressor(geometry, ["rating_reconciled"], alpha=90)
    model.fit(train, premium - level_train)
    adjusted = price_rows(test, level_test + model.predict(test))
    return {"simple_rating_mean": price_rows(test, level_test), "spread_geometry": adjusted,
            "spread_geometry_blend": .25 * adjusted + .75 * incumbent}


def evaluate():
    cleaned, _ = clean_all(COMPETITION)
    panel = prepare_frames(cleaned)
    position = {"S2": (bond_candidates, bond_alternatives), "S3": (stock_candidates, stock_alternatives),
                "S4": (revenue_candidates, revenue_alternatives), "S5": (sales_candidates, sales_alternatives)}
    records, residuals = [], []
    for subject in ("S3", "S4", "S5", "S2"):
        data = panel[subject]
        target = SUBJECTS[subject][3]
        available = data[target].notna()
        base, challenger = position[subject]
        folds = fold_masks(subject, data)
        if subject == "S3":
            # 2023Q4 is outside the six historical selection folds used for attempt 2.
            folds += [("2023Q4_confirm", data.quarter.lt("2023Q3"), data.quarter.eq("2023Q3"))]
        for name, fit, holdout in folds:
            train, test = data.loc[fit & available], data.loc[holdout & available]
            incumbent = base(train, test, True)[CURRENT[subject]]
            trial = {CURRENT[subject]: incumbent, **challenger(train, test, incumbent)}
            scale = currency_factor(test, "next_fx_mean") if subject == "S4" else 1
            actual = actual_values(subject, test)
            for method, forecast in trial.items():
                predicted = np.asarray(forecast * scale)
                if not np.isfinite(predicted).all():
                    continue
                error = rmse(actual, predicted)
                row = {"subject":subject, "fold":name, "method":method, "rmse":error, "nrmse":error/actual.std()}
                if subject == "S4":
                    top = actual >= np.quantile(actual, .90)
                    row["large_revenue_rmse"] = rmse(actual[top], predicted[top])
                records.append(row)
                if subject in ("S3", "S4", "S5") and method == CURRENT[subject]:
                    for sector in test.sector.unique():
                        mask = test.sector.eq(sector).to_numpy()
                        residual = actual[mask]-predicted[mask]
                        residuals.append({"subject":subject,"fold":name,"sector":sector,"n":int(mask.sum()),
                                          "mean_residual":residual.mean(),"rmse":rmse(actual[mask],predicted[mask])})
        report = pd.DataFrame(records)
        report.to_csv(REPORTS / "last_attempt_holdouts.csv", index=False)
        pd.DataFrame(residuals).to_csv(REPORTS / "last_attempt_sector_residuals.csv", index=False)
        table = report.loc[report.subject.eq(subject)].pivot(index="method",columns="fold",values="nrmse")
        primary = [column for column in table if not column.endswith("_confirm")]
        table["mean_primary"] = table[primary].mean(axis=1)
        print(subject, table.sort_values("mean_primary").round(5).to_string(), flush=True)


if __name__ == "__main__":
    evaluate()
