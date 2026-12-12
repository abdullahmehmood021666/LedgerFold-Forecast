"""Pricing and forecasting engines with chronological model comparison."""

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.cleaning import SUBJECTS


INITIAL = {"S1": "amortization", "S2": "spread_rating", "S3": "expanding_mean",
           "S4": "last_revenue", "S5": "seasonal_naive"}
RATINGS = {"AAA": 0, "AA": 1, "A": 2, "BBB": 3, "BB": 4, "B": 5}


def rmse(actual, predicted):
    return float(np.sqrt(np.mean(np.square(np.asarray(actual) - np.asarray(predicted)))))


def regressor(numeric, categorical=(), alpha=10, boosting=False):
    transform = ColumnTransformer([
        ("numeric", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                  StandardScaler()), list(numeric)),
        ("category", OneHotEncoder(handle_unknown="ignore", sparse_output=False), list(categorical)),
    ])
    model = (HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=12, min_samples_leaf=25,
                                           l2_regularization=2, random_state=13)
             if boosting else Ridge(alpha=alpha))
    return make_pipeline(transform, model)


def loan_payment(principal, annual_rate_pct, term_months):
    principal, monthly_rate, months = np.broadcast_arrays(
        np.asarray(principal, float), np.asarray(annual_rate_pct, float) / 1200,
        np.asarray(term_months, float))
    if (np.any(~np.isfinite(principal + monthly_rate + months)) or np.any(principal < 0)
            or np.any(months <= 0) or np.any(monthly_rate <= -1)):
        raise ValueError("Invalid principal, rate or term in amortization")
    denominator = -np.expm1(-months * np.log1p(monthly_rate))
    return np.divide(principal * monthly_rate, denominator, out=np.array(principal / months), where=monthly_rate != 0)


def loan_candidates(train, test, full):
    cols = ["principal_pkr", "annual_rate_pct", "term_months"]
    formula = loan_payment(*(test[col] for col in cols))
    results = {"amortization": np.round(formula, 2)}
    if full:
        train_formula = loan_payment(*(train[col] for col in cols))
        residual = train.monthly_payment - train_formula
        model = regressor(cols, ["purpose"], alpha=30)
        results["amortization_residual_ridge"] = np.round(
            formula + model.fit(train, residual).predict(test), 2)
        results["amortization_unrounded"] = formula
    return results


def bond_price(coupon, freq, years, yield_pct, schedule="fractional"):
    coupon, freq, years, yield_pct = np.broadcast_arrays(
        np.asarray(coupon, float), np.asarray(freq, float),
        np.asarray(years, float), np.asarray(yield_pct, float))
    if np.any(~np.isfinite(coupon + freq + years + yield_pct)) or np.any(freq <= 0) or np.any(years <= 0):
        raise ValueError("Invalid bond cash-flow inputs")
    periods = years * freq
    rate = yield_pct / (100 * freq)
    if np.any(rate <= -1):
        raise ValueError("Invalid yield for coupon frequency")
    coupon_payment = coupon / freq
    if schedule == "integer":
        periods = np.maximum(1, np.rint(periods))
    if schedule == "short_final":
        full_periods = np.floor(periods)
        stub = periods - full_periods
        discount_full = np.exp(-full_periods * np.log1p(rate))
        annuity = np.divide(1 - discount_full, rate, out=np.array(full_periods), where=rate != 0)
        discount_final = np.exp(-periods * np.log1p(rate))
        return coupon_payment * annuity + (100 + stub * coupon_payment) * discount_final
    discount = np.exp(-periods * np.log1p(rate))
    annuity = np.divide(1 - discount, rate, out=np.array(periods), where=rate != 0)
    return 100 * discount + coupon_payment * annuity


def price_rows(frame, spread, schedule="fractional"):
    return bond_price(frame.coupon_rate, frame.coupon_freq, frame.years_to_maturity,
                      frame.benchmark_yield_pct + spread, schedule)


def implied_spreads(train, schedule):
    values = []
    for row in train.itertuples():
        def error(yield_pct):
            return float(bond_price(row.coupon_rate, row.coupon_freq, row.years_to_maturity,
                                    yield_pct, schedule)) - row.price_per_100
        yield_pct = brentq(error, -40, 250)
        values.append(yield_pct - row.benchmark_yield_pct)
    return pd.Series(values, index=train.index)


def bond_rating_features(bonds, fundamentals):
    rating_history = fundamentals[["company_id", "quarter", "rating_as_of", "credit_rating"]].dropna()
    rating_history = rating_history.rename(columns={"credit_rating": "statement_rating"})
    statement_date = pd.PeriodIndex(rating_history.quarter, freq="Q").to_timestamp(how="end").normalize()
    rating_history["rating_effective"] = pd.to_datetime(rating_history.rating_as_of)
    rating_history["known_date"] = rating_history.rating_effective.where(
        rating_history.rating_effective.ge(statement_date), statement_date)
    bond_rows = bonds.assign(bond_date=pd.to_datetime(bonds.as_of_date)).sort_values("bond_date")
    linked = pd.merge_asof(
        bond_rows, rating_history.drop(columns=["quarter", "rating_as_of"]).sort_values("known_date"),
        by="company_id", left_on="bond_date", right_on="known_date", direction="backward",
    )
    rating_date = pd.to_datetime(linked.rating_date, errors="coerce")
    fresher = linked.statement_rating.notna() & (linked.rating_effective.gt(rating_date) | linked.credit_rating.isna())
    linked["rating_reconciled"] = linked.credit_rating.mask(fresher, linked.statement_rating)
    return linked


def bond_candidates(train, test, full):
    results = {}
    train = train.assign(rating_order=train.credit_rating.map(RATINGS))
    test = test.assign(rating_order=test.credit_rating.map(RATINGS))
    results["benchmark_only"] = price_rows(test, 0)
    for schedule in (("fractional", "integer", "short_final") if full else ("fractional",)):
        spread = implied_spreads(train, schedule)
        by_rating = spread.groupby(train.credit_rating).median()
        test_spread = test.credit_rating.map(by_rating).fillna(spread.median())
        suffix = "" if schedule == "fractional" else "_" + schedule
        results["spread_rating" + suffix] = price_rows(test, test_spread, schedule)
        if full:
            if schedule == "fractional":
                for name, rating in [("spread_statement_rating", "statement_rating"),
                                     ("spread_rating_asof", "rating_reconciled")]:
                    rates = spread.groupby(train[rating]).median()
                    results[name] = price_rows(
                        test, test[rating].map(rates).fillna(test_spread))
                asof_rating = train.rating_reconciled
                sensitivity = (price_rows(train, spread - .01) - price_rows(train, spread + .01)) / .02
                weight = pd.Series(sensitivity ** 2, index=train.index)
                weighted = (spread * weight).groupby(asof_rating).sum() / weight.groupby(asof_rating).sum()
                results["spread_rating_asof_price_weighted"] = price_rows(
                    test, test.rating_reconciled.map(weighted).fillna(test_spread))
            x = ["years_to_maturity", "benchmark_yield_pct", "coupon_freq", "rating_order", "coupon_rate"]
            by_year = regressor(x, ["credit_rating"], alpha=1).fit(train, spread)
            results["spread_ridge" + suffix] = price_rows(test, by_year.predict(test), schedule)
            train_base = price_rows(train, train.credit_rating.map(by_rating).fillna(spread.median()), schedule)
            residual = train.price_per_100 - train_base
            results["price_residual_ridge" + suffix] = (
                results["spread_rating" + suffix]
                + regressor(x, ["credit_rating"], alpha=1).fit(train, residual).predict(test))
    if full:
        x = ["years_to_maturity", "benchmark_yield_pct", "coupon_freq", "rating_order", "coupon_rate"]
        results["price_boosting"] = regressor(x, ["credit_rating"], boosting=True).fit(
            train, train.price_per_100).predict(test)
    return results


def stock_factor_features(stock):
    frame = stock.copy()
    by_company = frame.groupby("company_id", sort=False)
    by_quarter = frame.groupby("quarter", sort=False)
    by_sector = frame.groupby(["quarter", "sector"], sort=False)
    r = frame.return_1q
    frame["market_peers"] = (by_quarter.return_1q.transform("sum") - r) / (
        by_quarter.return_1q.transform("count") - 1)
    frame["sector_peers"] = (by_sector.return_1q.transform("sum") - r) / (
        by_sector.return_1q.transform("count") - 1)
    frame["relative_return"] = r - frame.sector_peers
    frame["momentum_rank"] = by_quarter.momentum_4q.rank(pct=True) - .5
    frame["relative_rank"] = frame.groupby("quarter").relative_return.rank(pct=True) - .5
    frame["mean_history"] = by_company.return_1q.transform(lambda x: x.expanding(min_periods=2).mean())
    for factor in ("market_peers", "sector_peers"):
        frame["product"] = r * frame[factor]
        grp = frame.groupby("company_id", sort=False)
        factor_mean = grp[factor].transform(lambda x: x.rolling(8, min_periods=4).mean())
        return_mean = grp.return_1q.transform(lambda x: x.rolling(8, min_periods=4).mean())
        covariance = grp["product"].transform(lambda x: x.rolling(8, min_periods=4).mean()) - factor_mean * return_mean
        variance = grp[factor].transform(lambda x: x.rolling(8, min_periods=4).var(ddof=0))
        frame[f"exposure_{factor}"] = covariance / (variance + 12)
        frame[f"interaction_{factor}"] = frame[f"exposure_{factor}"] * frame[factor]
    frame["fat_tail"] = r.abs() * r / 20
    frame["risk_momentum"] = frame.volatility_4q * r / 10
    frame["financial_momentum"] = frame.debt_ratio_lag * r
    return frame.drop(columns="product")


def stock_features(stock, fundamentals):
    df = stock.sort_values(["company_id", "quarter"]).copy()
    group = df.groupby("company_id", sort=False)
    df["return_1q"] = 100 * group.close.pct_change(fill_method=None)
    df["return_lag2"] = df.groupby("company_id").return_1q.shift(1)
    df["return_lag3"] = df.groupby("company_id").return_1q.shift(2)
    df["momentum_4q"] = 100 * group.close.pct_change(4, fill_method=None)
    df["volatility_4q"] = df.groupby("company_id").return_1q.transform(
        lambda x: x.rolling(4, min_periods=2).std())
    df["mean_return_4q"] = df.groupby("company_id").return_1q.transform(
        lambda x: x.rolling(4, min_periods=1).mean())
    df["sector_last_return"] = df.groupby(["quarter", "sector"]).return_1q.transform("mean")
    df["market_last_return"] = df.groupby("quarter").return_1q.transform("mean")
    df["sma_gap"] = np.log(df.close / df.sma_trailing_5q)
    df["log_close"] = np.log(df.close)
    df["log_volume"] = np.log(df.volume_k)
    df["volume_ratio"] = np.log(df.volume_k / group.volume_k.transform(
        lambda x: x.rolling(4, min_periods=1).median()))
    df["next_season"] = (pd.PeriodIndex(df.quarter, freq="Q") + 1).quarter.astype(str)

    fundamentals = fundamentals.sort_values(["company_id", "quarter"]).copy()
    fundamentals["debt_ratio_lag"] = fundamentals.total_debt / fundamentals.total_assets
    fundamentals["margin_lag"] = fundamentals.net_income / fundamentals.revenue
    fundamentals["rev_growth_lag"] = fundamentals.groupby("company_id").revenue.pct_change(fill_method=None)
    # Allow one quarter for statements to become available.
    fundamentals["quarter"] = (pd.PeriodIndex(fundamentals.quarter, freq="Q") + 1).astype(str)
    cols = ["company_id", "quarter", "debt_ratio_lag", "margin_lag", "rev_growth_lag"]
    features = df.merge(fundamentals[cols], on=["company_id", "quarter"], how="left", validate="one_to_one")
    return stock_factor_features(features)


def stock_candidates(train, test, full):
    target = "next_q_return_pct"
    avg = train[target].mean()
    results = {"expanding_mean": np.full(len(test), avg)}
    if full:
        results["zero_return"] = np.zeros(len(test))
        ids = ["company_id"]
        group = train.groupby(ids)[target].agg(["sum", "count"])
        posterior = (group["sum"] + 24 * avg) / (group["count"] + 24)
        results["shrunk_company_mean"] = test.company_id.map(posterior).fillna(avg).to_numpy()
        season_means = train.groupby(["sector", "next_season"])[target].agg(["sum", "count"])
        sector_posterior = (season_means["sum"] + 50 * avg) / (season_means["count"] + 50)
        keys = pd.MultiIndex.from_frame(test[["sector", "next_season"]])
        results["shrunk_sector_season"] = sector_posterior.reindex(keys).fillna(avg).to_numpy()
        numeric = ["return_1q", "momentum_4q", "volatility_4q", "mean_return_4q", "sma_gap", "log_volume",
                   "log_close", "volume_ratio", "debt_ratio_lag", "margin_lag", "rev_growth_lag",
                   "sector_last_return", "market_last_return"]
        cats = ["sector", "next_season"]
        for alpha in (30, 300, 1500):
            results[f"return_ridge_{alpha}"] = regressor(numeric, cats, alpha=alpha).fit(
                train, train[target]).predict(test)
        factor_features = ["relative_return", "momentum_rank", "relative_rank", "mean_history",
                           "exposure_market_peers", "exposure_sector_peers",
                           "interaction_market_peers", "interaction_sector_peers"]
        results["relative_factor_ridge"] = regressor(numeric + factor_features, cats, alpha=300).fit(
            train, train[target]).predict(test)
        ar_features = ["return_1q", "return_lag2", "return_lag3", "log_close"]
        results["autoregressive_ridge"] = regressor(ar_features, ["sector"], alpha=100).fit(
            train, train[target]).predict(test)
        results["autoregressive_company_ridge"] = regressor(
            ar_features, ["company_id"], alpha=15).fit(train, train[target]).predict(test)
        boosted = regressor(numeric, cats, boosting=True).fit(train, train[target]).predict(test)
        results["return_boosting"] = boosted
        results["shrunk_return_boosting"] = .25 * boosted + .75 * avg
    return results


def revenue_features(fund, macro):
    df = fund.sort_values(["company_id", "quarter"]).copy()
    exchange = macro[["month", "usd_pkr"]].drop_duplicates("month").sort_values("month").copy()
    exchange["quarter"] = pd.PeriodIndex(exchange.month, freq="M").asfreq("Q").astype(str)
    rates = exchange.groupby("quarter").usd_pkr.agg(fx_mean="mean", fx_end="last")
    df = df.join(rates, on="quarter")
    periods = pd.PeriodIndex(df.quarter, freq="Q")
    df["target_period"] = (periods + 1).astype(str)
    df["season"] = (periods + 1).quarter.astype(str)
    for col in rates:
        df["next_" + col] = df.target_period.map(rates[col])
    df["revenue_pkr"] = df.revenue * np.where(df.currency.eq("USD"), df.fx_mean, 1)
    group = df.groupby("company_id", sort=False)
    for field in ["revenue", "revenue_pkr"]:
        for lag in (1, 2, 3, 4):
            df[f"{field}_lag{lag}"] = group[field].shift(lag)
    df["growth_1q"] = np.log(df.revenue / df.revenue_lag1)
    df["growth_4q"] = np.log(df.revenue / df.revenue_lag4)
    df["growth_pkr_1q"] = np.log(df.revenue_pkr / df.revenue_pkr_lag1)
    df["growth_pkr_4q"] = np.log(df.revenue_pkr / df.revenue_pkr_lag4)
    df["margin"] = df.net_income / df.revenue
    df["cogs_ratio"] = df.cogs / df.revenue
    df["debt_ratio"] = df.total_debt / df.total_assets
    df["asset_turnover"] = df.revenue / df.total_assets
    df["asset_growth"] = np.log(df.total_assets / group.total_assets.shift(1))
    df["log_revenue_pkr"] = np.log(df.revenue_pkr)
    return df


def revenue_candidates(train, test, full):
    # Label and recent revenue share reporting units, so fit log growth before applying FX.
    last = test.revenue.fillna(test.revenue_lag1).fillna(test.revenue_lag3)
    results = {"last_revenue": last.to_numpy()}
    if full:
        seasonal = test.revenue_lag3.fillna(last)
        pair = train.rev_next_q.gt(0) & train.revenue.gt(0)
        fit = train.loc[pair]
        growth = np.log(fit.rev_next_q / fit.revenue)
        relative_fx = np.where(fit.currency.eq("USD"), fit.next_fx_mean / fit.fx_mean, 1)
        growth_pkr = growth + np.log(relative_fx)
        results["seasonal_naive"] = seasonal.to_numpy()
        results["damped_yoy"] = (seasonal * np.exp(test.growth_4q.clip(-.35, .35).fillna(0) * .7)).to_numpy()
        results["damped_momentum"] = (last * np.exp(test.growth_1q.clip(-.30, .30).fillna(0) * .35)).to_numpy()
        results["mean_growth"] = (last * np.exp(growth.mean())).to_numpy()
        typical = growth.groupby(fit.season).mean()
        results["season_mean_growth"] = (last * np.exp(test.season.map(typical).fillna(growth.mean()))).to_numpy()
        features = ["growth_1q", "growth_4q", "growth_pkr_1q", "growth_pkr_4q", "log_revenue_pkr",
                    "margin", "cogs_ratio", "debt_ratio", "asset_turnover", "asset_growth"]
        cats = ["currency", "sector", "season"]
        for alpha in (10, 100, 500):
            model = regressor(features, cats, alpha=alpha)
            results[f"revenue_ridge_{alpha}"] = (last * np.exp(model.fit(fit, growth).predict(test))).to_numpy()
        model = regressor(features, cats, boosting=True)
        results["revenue_boosting"] = (last * np.exp(model.fit(fit, growth).predict(test))).to_numpy()
        model = regressor(features, cats, alpha=100).fit(fit, growth_pkr)
        fx_ratio = np.where(test.currency.eq("USD"), test.next_fx_mean / test.fx_mean, 1)
        results["pkr_growth_ridge"] = (last * np.exp(model.predict(test)) / fx_ratio).to_numpy()
        # Estimate growth on the very same prior-season base used by the seasonal forecast.
        eligible = fit.revenue_lag3.gt(0)
        seasonal_fit = fit.loc[eligible]
        seasonal_growth = np.log(seasonal_fit.rev_next_q / seasonal_fit.revenue_lag3)
        for label, weight in (("regularized_seasonal_growth", False), ("weighted_seasonal_growth", True)):
            model = regressor(features, cats, alpha=100)
            level = seasonal_fit.revenue_lag3 * np.where(
                seasonal_fit.currency.eq("USD"), seasonal_fit.next_fx_mean, 1)
            sample_weight = np.square(level / np.median(level)).clip(.03, 40)
            kwargs = {"ridge__sample_weight": sample_weight} if weight else {}
            model.fit(seasonal_fit, seasonal_growth, **kwargs)
            results[label] = (seasonal * np.exp(model.predict(test).clip(-.35, .45))).to_numpy()
        results["damped_yoy_fx_adjusted"] = (
            test.revenue_pkr_lag3.fillna(test.revenue_pkr)
            * np.exp(test.growth_pkr_4q.clip(-.35, .35).fillna(0) * .7)
            / np.where(test.currency.eq("USD"), test.next_fx_mean, 1)
        ).to_numpy()
        results["seasonal_boosting_ensemble"] = (
            .7 * results["damped_yoy"] + .3 * results["revenue_boosting"])
        results["revenue_ridge_ensemble"] = .65 * results["revenue_ridge_100"] + .35 * results["revenue_boosting"]
        from src.sprint_forecasts import weighted_revenue_level
        weighted_level = weighted_revenue_level(train, test)
        results["weighted_level_65"] = .65 * weighted_level + .35 * results["seasonal_boosting_ensemble"]
    return results


def sales_features(macro):
    df = macro.sort_values(["sector", "month"]).copy()
    month = pd.PeriodIndex(df.month, freq="M")
    df["season"] = month.month.astype(str)
    df["trend"] = (month.asi8 - month.asi8.min()) / 12
    angle = 2 * np.pi * (month.month - 1) / 12
    df["sin1"], df["cos1"] = np.sin(angle), np.cos(angle)
    df["sin2"], df["cos2"] = np.sin(2 * angle), np.cos(2 * angle)
    group = df.groupby("sector", sort=False)
    df["lag12"] = group.sales_pkr_m.shift(12)
    df["lag24"] = group.sales_pkr_m.shift(24)
    df["last_yoy"] = df.lag12 - df.lag24
    return df


def sales_candidates(train, test, full):
    lag = test.lag12.fillna(test.sector.map(train.groupby("sector").sales_pkr_m.mean()))
    results = {"seasonal_naive": lag.to_numpy()}
    if full:
        results["damped_last_yoy"] = (lag + .4 * test.last_yoy.fillna(0)).to_numpy()
        macro = ["usd_pkr", "policy_rate_pct", "cpi_yoy_pct"]
        fourier = ["sin1", "cos1", "sin2", "cos2"]
        features = ["trend", *fourier, *macro, "lag12", "last_yoy"]
        for alpha in (1, 10, 50):
            results[f"sales_ridge_{alpha}"] = regressor(features, ["sector", "season"], alpha=alpha).fit(
                train, train.sales_pkr_m).predict(test)
        results["sales_boosting"] = regressor(features, ["sector", "season"], boosting=True).fit(
            train, train.sales_pkr_m).predict(test)
        for name in ["sector_trend_month", "sector_trend_fourier", "sector_trend_macro",
                     "sector_macro", "sector_ridge_macro", "sector_yoy_ridge", "shared_macro"]:
            results[name] = np.empty(len(test))
        # Group-specific intercepts, time trends and seasonal patterns prevent large sectors
        # from dictating the absolute sales levels of smaller sectors.
        for sector in test.sector.unique():
            a = train.loc[train.sector.eq(sector)]
            mask = test.sector.eq(sector).to_numpy()
            b = test.loc[mask]
            target = a.sales_pkr_m
            month_train = np.eye(12)[a.season.astype(int) - 1, 1:]
            month_test = np.eye(12)[b.season.astype(int) - 1, 1:]
            x = np.column_stack([a.trend, month_train])
            z = np.column_stack([b.trend, month_test])
            results["sector_trend_month"][mask] = LinearRegression().fit(x, target).predict(z)
            for name, cols, alpha in [
                ("sector_trend_fourier", ["trend", *fourier], 0),
                ("sector_trend_macro", ["trend", *fourier, *macro], 0),
                ("sector_macro", [*fourier, *macro], 0),
                ("sector_ridge_macro", ["trend", *fourier, *macro], 2),
            ]:
                model = (LinearRegression() if alpha == 0 else
                         make_pipeline(StandardScaler(), Ridge(alpha=alpha)))
                results[name][mask] = model.fit(a[cols], target).predict(b[cols])
            local = a.lag12.notna()
            model = regressor([*macro, "trend", *fourier, "last_yoy"], alpha=12)
            results["sector_yoy_ridge"][mask] = lag[mask] + model.fit(
                a.loc[local], a.loc[local, "sales_pkr_m"] - a.loc[local, "lag12"]).predict(b)
        # Common macro sensitivities with a separate trend and seasonality for each sector.
        sectors = sorted(train.sector.unique())
        sector_a = pd.get_dummies(train.sector).reindex(columns=sectors, fill_value=0).to_numpy(float)
        sector_b = pd.get_dummies(test.sector).reindex(columns=sectors, fill_value=0).to_numpy(float)
        def shared_features(frame, onehot):
            interactions = [onehot * frame[col].to_numpy()[:, None] for col in ["trend", *fourier]]
            return np.column_stack([onehot, *interactions, frame[macro]])
        results["shared_macro"] = LinearRegression().fit(
            shared_features(train, sector_a), train.sales_pkr_m).predict(shared_features(test, sector_b))
        def shared_log_features(frame, onehot):
            seasonal = [onehot * frame[col].to_numpy()[:, None] for col in ["trend", "sin1", "cos1"]]
            return np.column_stack([onehot, *seasonal, frame[macro]])
        model = LinearRegression().fit(shared_log_features(train, sector_a), np.log(train.sales_pkr_m))
        results["shared_log_macro"] = np.exp(model.predict(shared_log_features(test, sector_b)))
        results["macro_scale_ensemble"] = .5 * results["shared_macro"] + .5 * results["shared_log_macro"]
        results["sales_trend_ensemble"] = (.5 * results["sector_trend_macro"] +
                                           .25 * results["sector_trend_fourier"] +
                                           .25 * results["shared_macro"])
    return results


ENGINES = {"S1": loan_candidates, "S2": bond_candidates, "S3": stock_candidates,
           "S4": revenue_candidates, "S5": sales_candidates}


def prepare_frames(cleaned):
    return {
        "S1": cleaned["S1"], "S2": bond_rating_features(cleaned["S2"], cleaned["S4"]),
        "S3": stock_features(cleaned["S3"], cleaned["S4"]),
        "S4": revenue_features(cleaned["S4"], cleaned["S5"]),
        "S5": sales_features(cleaned["S5"]),
    }


def fold_masks(subject, data):
    period = SUBJECTS[subject][2]
    if subject in ("S1", "S2", "S5"):
        return [(str(year), data[period].str[:4].lt(str(year)), data[period].str[:4].eq(str(year)))
                for year in (2020, 2021, 2022, 2023)]
    if subject == "S3":
        origins = ["2019Q4", "2020Q4", "2021Q4", "2022Q4", "2023Q1", "2023Q2"]
    else:
        origins = ["2019Q4", "2020Q4", "2021Q4", "2022Q4"]
    return [(str(pd.Period(origin, freq="Q") + 1), data[period].lt(origin), data[period].eq(origin))
            for origin in origins]


def actual_values(subject, frame):
    target = frame[SUBJECTS[subject][3]].to_numpy()
    if subject == "S4":
        target = target * currency_factor(frame, "next_fx_mean")
    return target


def currency_factor(frame, mode):
    return np.where(frame.currency.eq("USD"), frame[mode], 1)


def validation(frames):
    records = []
    for subject, data in frames.items():
        labeled = data[SUBJECTS[subject][3]].notna()
        for name, training, holdout in fold_masks(subject, data):
            train, test = data.loc[training & labeled], data.loc[holdout & labeled]
            actual = actual_values(subject, test)
            std = float(np.std(actual))
            for method, predicted in ENGINES[subject](train, test, True).items():
                if subject == "S4":
                    predicted = predicted * currency_factor(test, "next_fx_mean")
                if not np.isfinite(predicted).all():
                    raise ValueError(f"Nonfinite validation prediction for {subject} {method}")
                error = rmse(actual, predicted)
                records.append({"subject": subject, "fold": name, "method": method,
                                "training_rows": len(train), "validation_rows": len(test),
                                "rmse": error, "target_std": std, "nrmse": error / std})
    comparisons = pd.DataFrame(records)
    summary = (comparisons.assign(squared_error=lambda d: d.rmse ** 2 * d.validation_rows)
               .groupby(["subject", "method"], as_index=False)
               .agg(mean_nrmse=("nrmse", "mean"), sum_squared_error=("squared_error", "sum"),
                    validation_rows=("validation_rows", "sum"), folds=("fold", "size"))
               .sort_values(["subject", "mean_nrmse", "method"]))
    summary["pooled_rmse"] = np.sqrt(summary.pop("sum_squared_error") / summary.validation_rows)
    selections = summary.drop_duplicates("subject").set_index("subject").method.to_dict()
    summary["selected"] = summary.method.eq(summary.subject.map(selections))
    return comparisons, summary, selections


def predict_frames(frames, selectors, full):
    predictions = {}
    for subject, df in frames.items():
        _, entity, period, target, cutoff = SUBJECTS[subject]
        train = df.loc[df[period].lt(cutoff) & df[target].notna()]
        test = df.loc[df[period].ge(cutoff)].copy()
        candidates = ENGINES[subject](train, test, full)
        method = selectors[subject]
        answer = candidates[method]
        test["native_answer"] = answer
        test["conversion_factor"] = currency_factor(test, "next_fx_mean") if subject == "S4" else 1.0
        answer = answer * test.conversion_factor
        if subject == "S2":
            answer = np.round(answer, 2)
        test["answer"] = answer
        test["method"] = method
        test["entity_id"] = test[entity]
        if subject in ("S1", "S2"):
            test["period"] = ""
        elif subject in ("S3", "S4"):
            test["period"] = (pd.PeriodIndex(test[period], freq="Q") + 1).astype(str)
        else:
            test["period"] = test[period]
        predictions[subject] = test[["entity_id", "period", "answer", "method", "native_answer", "conversion_factor"]].assign(subject=subject)
    return pd.concat(predictions.values(), ignore_index=True)
