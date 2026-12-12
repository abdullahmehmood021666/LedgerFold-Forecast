"""Small S4/S5 forecasting alternatives evaluated on chronological holdouts."""

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from src.engines import currency_factor, regressor


def revenue_regression_inputs(train, test):
    # Quartiles and all learned transformations are fitted within the training fold.
    train = train.loc[train.revenue.gt(0) & train.rev_next_q.gt(0)].copy()
    test = test.copy()
    feature_set = [
        "relative_lag1", "relative_lag2", "relative_lag3", "relative_lag4",
        "growth_pkr_1q", "growth_pkr_4q", "margin", "cogs_ratio", "debt_ratio",
        "asset_turnover", "asset_growth", "log_revenue_pkr", "recent_volatility",
    ]
    for frame in (train, test):
        for lag in (1, 2, 3, 4):
            frame[f"relative_lag{lag}"] = np.log(frame[f"revenue_lag{lag}"] / frame.revenue)
        logs = np.log(frame[["revenue", "revenue_lag1", "revenue_lag2", "revenue_lag3"]])
        frame["recent_volatility"] = logs.std(axis=1)
        frame["sector_season"] = frame.sector + "_" + frame.season
        frame["currency_season"] = frame.currency + "_" + frame.season
        frame["revenue_base"] = np.exp(logs.mean(axis=1))
    weight = train.revenue * currency_factor(train, "next_fx_mean")
    weight = np.square(weight / weight.median()).clip(.02, 100)
    categorical = ["currency_season", "sector", "season", "sector_season", "company_id"]
    return train, test, feature_set, categorical, weight


def weighted_revenue_level(train, test):
    train, test, numeric, categorical, weight = revenue_regression_inputs(train, test)
    target = np.log(train.rev_next_q / train.revenue_base)
    model = regressor(numeric, categorical, alpha=50)
    model.fit(train, target, ridge__sample_weight=weight)
    return (test.revenue_base * np.exp(model.predict(test).clip(-.45, .45))).to_numpy()


def revenue_alternatives(train, test, baseline):
    train, test, feature_set, categorical, weight = revenue_regression_inputs(train, test)
    out = {}
    # A level forecast anchored on several already-realized quarters reduces transient level noise.
    for anchor in ("revenue", "revenue_base"):
        base = test[anchor].fillna(test.revenue_base)
        y = np.log(train.rev_next_q / train[anchor])
        for alpha in (50, 200):
            model = regressor(feature_set, categorical, alpha=alpha)
            model.fit(train, y, ridge__sample_weight=weight)
            correction = model.predict(test).clip(-.45, .45)
            out[f"weighted_log_{anchor}_{alpha}"] = (base * np.exp(correction)).to_numpy()
    if "damped_yoy" in baseline:
        damped = baseline["damped_yoy"]
        boosted = baseline["revenue_boosting"]
        for fraction in (.2, .4, .5, .6, .8):
            out[f"seasonal_weight_{int(fraction*100)}"] = fraction * damped + (1 - fraction) * boosted
        current = baseline["seasonal_boosting_ensemble"]
        for anchor in ("revenue", "revenue_base"):
            for fraction in (.25, .5):
                name = f"weighted_{anchor}_blend_{int(fraction*100)}"
                out[name] = (1 - fraction) * current + fraction * out[f"weighted_log_{anchor}_200"]
        seasonal = test.revenue_lag3.fillna(test.revenue_base)
        annual = test.growth_4q.clip(-.35, .35).fillna(0)
        for damp in (.35, .55, .85, 1.0):
            trend = seasonal * np.exp(damp * annual)
            out[f"seasonal_decay_{int(damp*100)}"] = .7 * trend.to_numpy() + .3 * boosted
    return out


def sales_alternatives(train, test, baseline):
    sectors = sorted(train.sector.unique())
    macro_columns = ["usd_pkr", "policy_rate_pct", "cpi_yoy_pct"]
    center = train[macro_columns].mean()
    spread = train[macro_columns].std(ddof=0)
    fitted_level = train.groupby("sector").sales_pkr_m.median()

    def pieces(frame, second=False, leverage=False, vary=.15):
        codes = pd.get_dummies(frame.sector).reindex(columns=sectors, fill_value=0).to_numpy(float)
        macro = ((frame[macro_columns] - center) / spread).to_numpy()
        # Shrink the sector-specific macro deviations more than the common sensitivities.
        extra = [vary * codes * column[:, None] for column in macro.T]
        fourier = ["sin1", "cos1", "sin2", "cos2"] if second else ["sin1", "cos1"]
        interactions = [codes * frame[col].to_numpy()[:, None] for col in ["trend", *fourier]]
        if leverage:
            mid = frame.trend.to_numpy() - train.trend.mean()
            interactions.extend([.3 * mid[:, None] * codes * frame[col].to_numpy()[:, None]
                                 for col in ["sin1", "cos1"]])
        return np.column_stack([codes * 20, *interactions, macro, *extra])

    sales = train.sales_pkr_m.to_numpy()
    levels_train, levels_test = train.sector.map(fitted_level), test.sector.map(fitted_level)
    out = {}
    for second, leverage, vary in ((False, False, 0), (False, False, .15), (True, False, .15),
                                   (False, True, .15), (False, False, .4)):
        a = pieces(train, second, leverage, vary)
        b = pieces(test, second, leverage, vary)
        for space in ("log", "relative", "absolute"):
            target = np.log(sales) if space == "log" else sales / levels_train if space == "relative" else sales
            name = f"macro_{space}_{int(second)}{int(leverage)}_{int(vary*100)}"
            model = Ridge(alpha=.12).fit(a, target)
            pred = model.predict(b)
            out[name] = (np.exp(pred) if space == "log" else
                         pred * levels_test.to_numpy() if space == "relative" else pred)
            if "shared_log_macro" in baseline:
                out[name + "_blend"] = .65 * baseline["shared_log_macro"] + .35 * out[name]
    # Apply a forecast-origin correction from the most recent December residuals at most.
    actual = train.sales_pkr_m.to_numpy()
    model = Ridge(alpha=.12).fit(pieces(train, vary=0), np.log(actual))
    residuals = train.assign(res=np.log(actual) - model.predict(pieces(train, vary=0)))
    recent = residuals.loc[residuals.month.ge(sorted(train.month.unique())[-4])]
    common = recent.res.mean()
    local = recent.groupby("sector").res.mean()
    correction = (.6 * common + .4 * test.sector.map(local).fillna(common)).to_numpy()
    if "shared_log_macro" in baseline:
        month = test.season.astype(int).to_numpy()
        for strength in (.35, .7):
            out[f"macro_recent_residual_{int(strength*100)}"] = (
                baseline["shared_log_macro"] * np.exp(strength * correction * np.exp(-(month - 1) / 6))
            )
    return out

