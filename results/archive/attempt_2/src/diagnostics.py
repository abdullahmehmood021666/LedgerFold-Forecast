"""Additional evidence and paired cleaning comparisons."""

import numpy as np
import pandas as pd

from src.engines import currency_factor, fold_masks, loan_payment, revenue_candidates, rmse


def add_cross_source_findings(frames, audit):
    bonds = frames["S2"]
    differences = bonds.statement_rating.notna() & bonds.credit_rating.ne(bonds.statement_rating)
    corrected = differences & bonds.rating_reconciled.ne(bonds.credit_rating)
    columns = ["bond_id", "company_id", "as_of_date", "credit_rating", "rating_date",
               "statement_rating", "rating_effective", "rating_reconciled"]
    audit.check("bonds and fundamentals", bonds, differences, "Conflicting as-of credit ratings", columns,
                "Joined on canonical company ID and used only statement records known by the bond's as-of date.",
                "Compared bond-only, statement-only and most-recent rating rules on chronological holdouts.",
                "Using the fresher rating can correct material spread mispricing.")
    for label, label_mask in [("Historical", bonds.price_per_100.notna()), ("Test", bonds.price_per_100.isna())]:
        audit.check("bonds and fundamentals", bonds, corrected & label_mask, f"{label} stale ratings replaced",
                    columns, "Selected a strictly later rating that was observable at the pricing date.",
                    "Retained more recent bond-specific ratings even when they disagree with the statement.",
                    "See the spread_rating and spread_rating_asof candidates for a paired validation comparison.")
    periods = (bonds.years_to_maturity * bonds.coupon_freq).mod(1)
    audit.check("bonds", bonds, periods.ne(0), "Maturity with an incomplete coupon period",
                ["bond_id", "years_to_maturity", "coupon_freq"],
                "Checked whether the number of coupon periods is an integer.",
                "Compared fractional, nearest-integer and short-final cash-flow schedules.",
                "The three schedules should agree on the supplied integer-period grid.")


def cleaning_impacts(competition, reports, frames, comparison, selectors):
    loans = frames["S1"].set_index("loan_id")
    raw = pd.read_csv(competition / "loans.csv").set_index("loan_id").reindex(loans.index)
    results = []

    def append(subject, label, condition, truth, before, after):
        a, b = rmse(truth, before), rmse(truth, after)
        results.append({"subject": subject, "comparison": label, "subset": condition, "rows": len(truth),
                        "before_rmse": a, "after_rmse": b, "reduction": a - b})

    history = loans.loc[loans.monthly_payment.notna()]
    fractional = history.loc[raw.loc[history.index].annual_rate_pct.between(.01, .99)]
    paid = fractional.monthly_payment
    bad_rate = raw.loc[fractional.index].annual_rate_pct
    principal, term = fractional.principal_pkr, fractional.term_months
    corrected = np.round(loan_payment(principal, fractional.annual_rate_pct, term), 2)
    append("S1", "Rate unit normalization", "Historical fraction-format loans",
           paid, loan_payment(principal, bad_rate, term), corrected)
    wrong_term = history.loc[raw.loc[history.index].term_months.le(0)]
    median = history.loc[history.start_date.lt("2020-01-01"), "term_months"].median()
    principal, rate = wrong_term.principal_pkr, wrong_term.annual_rate_pct
    append("S1", "Date-based term recovery", "Historical invalid term versus early-history median",
           wrong_term.monthly_payment, loan_payment(principal, rate, median),
           np.round(loan_payment(principal, rate, wrong_term.term_months), 2))
    names = ["spread_rating", "spread_rating_asof_price_weighted"]
    metrics = comparison.set_index(["subject", "method"])
    before, after = [metrics.loc[("S2", name)].pooled_rmse for name in names]
    results.append({"subject": "S2", "comparison": "As-of rating reconciliation with sensitivity weights",
                    "subset": "Chronological bond holdouts", "rows": int(metrics.loc[("S2", names[0])].validation_rows),
                    "before_rmse": before, "after_rmse": after, "reduction": before - after})
    pd.DataFrame(results).to_csv(reports / "cleaning_impact.csv", index=False)

    # There is no second native PKR label for USD filers. This is a sensitivity comparison
    # against the explicit quarterly-average FX convention, on USD rows only.
    revenue = frames["S4"]
    labeled = revenue.rev_next_q.notna()
    exchange = []
    for fold, training, holdout in fold_masks("S4", revenue):
        train = revenue.loc[training & labeled]
        usd = revenue.loc[holdout & labeled & revenue.currency.eq("USD")]
        forecast = revenue_candidates(train, usd, True)[selectors["S4"]]
        proxy = usd.rev_next_q * usd.next_fx_mean
        for fx in ("next_fx_mean", "next_fx_end", "fx_end"):
            predicted = forecast * currency_factor(usd, fx)
            exchange.append({"fold": fold, "conversion": fx, "rows": len(usd),
                             "rmse_against_quarter_average_proxy": rmse(proxy, predicted),
                             "normalized_rmse_against_proxy": rmse(proxy, predicted) / np.std(proxy)})
    pd.DataFrame(exchange).to_csv(reports / "fx_sensitivity.csv", index=False)

