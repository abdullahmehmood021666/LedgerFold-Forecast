"""Clean bundled data and record reproducible audit evidence."""

import hashlib
import json
import re

import numpy as np
import pandas as pd

SUBJECTS = {
    "S1": ("loans", "loan_id", "start_date", "monthly_payment", "2024-01-01"),
    "S2": ("bonds", "bond_id", "as_of_date", "price_per_100", "2024-01-01"),
    "S3": ("stock_prices", "company_id", "quarter", "next_q_return_pct", "2023Q4"),
    "S4": ("fundamentals", "company_id", "quarter", "rev_next_q", "2023Q4"),
    "S5": ("macro_sector_sales", "sector", "month", "sales_pkr_m", "2024-01"),
}
NUMERIC = {
    "S1": "principal_pkr annual_rate_pct term_months collateral_value_pkr annual_debt_service monthly_payment",
    "S2": "face_value_pkr coupon_rate coupon_freq years_to_maturity benchmark_yield_pct price_per_100",
    "S3": "close volume_k sma_5q next_q_return_pct",
    "S4": "revenue cogs net_income total_assets total_debt equity rev_next_q",
    "S5": "sales_pkr_m usd_pkr policy_rate_pct cpi_yoy_pct",
}
MISSING = {"", "n/a", "na", "--", "null", "none", "nan", "?"}


def canonical_company(value):
    match = re.fullmatch(r"(?:PK\s*-?\s*)?(\d+)", str(value).strip().upper())
    return f"PK-{int(match[1]):04d}" if match else pd.NA


class Audit:
    def __init__(self):
        self.entries = []
        self.sources = []

    def check(self, source, frame, mask, issue, columns, detection, correction, impact):
        mask = pd.Series(mask, index=frame.index).fillna(False).astype(bool)
        sample = frame.loc[mask, columns].head(3).fillna("<missing>").astype(str)
        self.entries.append({
            "dataset": source, "issue": issue, "columns": columns,
            "affected_records": int(mask.sum()), "examples": sample.to_dict("records"),
            "detection": detection, "correction": correction, "impact": impact,
        })

    def save(self, reports):
        (reports / "cleaning_log.json").write_text(
            json.dumps({"sources": self.sources, "checks": self.entries}, indent=2), encoding="utf-8")
        lines = ["# Data audit", "", "| Dataset | Records | Original SHA-256 |", "|---|---:|---|"]
        for item in self.sources:
            lines.append(f"| {item['file']} | {item['rows']} | {item['sha256']} |")
        current = None
        for item in self.entries:
            if item["dataset"] != current:
                current = item["dataset"]
                lines += ["", f"## {current}"]
            lines += [
                "", f"### {item['issue']} ({item['affected_records']:,} records)", "",
                "Columns studied are " + ", ".join(item["columns"]) + ". " + item["detection"],
                item["correction"], item["impact"], "",
            ]
            for example in item["examples"]:
                lines.append("- Observed values " + json.dumps(example, ensure_ascii=True))
        (reports / "audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_source(root, subject, audit):
    source, entity, period, target, test_cutoff = SUBJECTS[subject]
    path = root / f"{source}.csv"
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    audit.sources.append({"file": path.name, "rows": len(raw),
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})

    def check(frame, mask, title, columns, detection, correction, impact):
        audit.check(source, frame, mask, title, columns, detection, correction, impact)

    df = raw.apply(lambda values: values.str.strip())
    whitespace = raw.ne(df)
    for col in whitespace.columns[whitespace.any()]:
        check(raw, whitespace[col], "Surrounding whitespace", [col],
              "Compared raw strings with trimmed strings.", "Trimmed before matching and parsing.",
              "Whitespace can prevent an exact join.")
    check(raw, raw.duplicated(), "Extra exact duplicate rows", [entity, period],
          "Compared every field in each row.", "Kept one copy of identical rows.",
          "Duplicates can overweight records in validation.")
    if "company_id" in df:
        canonical = df["company_id"].map(canonical_company)
        check(raw, canonical.ne(raw["company_id"]), "Noncanonical company IDs", ["company_id"],
              "Compared with a PK prefix and zero-padded numeric identifier.",
              "Mapped numeric, hyphenated and unhyphenated forms to PK-NNNN.",
              "Enables safe cross-source joins.")
        check(raw, canonical.isna(), "Unparseable company IDs", ["company_id"],
              "Required a numeric ID with an optional PK prefix and hyphen.",
              "Reject unparseable identifiers.", "Prevents silent entity loss.")
        if canonical.isna().any():
            raise ValueError(f"{source} contains unparseable company IDs")
        df["company_id"] = canonical

    keys = [entity] if subject in ("S1", "S2") else [entity, period]
    df = df.drop_duplicates()
    conflicts = df.duplicated(keys, keep=False)
    check(df, conflicts, "Conflicting rows on canonical keys", keys,
          "Checked for repeated keys after whitespace and ID normalization and full-row deduplication.",
          "Reject ambiguous keys pending source reconciliation.", "Prevents nonunique predictions and join amplification.")
    if conflicts.any():
        raise ValueError(f"{source} contains conflicting records")

    period_pattern = r"\d{4}Q[1-4]" if subject in ("S3", "S4") else (
        r"\d{4}-(?:0[1-9]|1[0-2])" if subject == "S5" else r"\d{4}-\d{2}-\d{2}")
    bad_period = ~df[period].str.fullmatch(period_pattern)
    if subject in ("S1", "S2"):
        bad_period |= pd.to_datetime(df[period], format="%Y-%m-%d", errors="coerce").isna()
    check(raw, bad_period, "Invalid observation periods", [entity, period],
          "Checked the subject's quarter, month or calendar-date format.",
          "Reject invalid observation periods.", "Prevents misordered or mistimed training examples.")
    if bad_period.any():
        raise ValueError(f"{source} contains invalid observation periods")

    for col in NUMERIC[subject].split():
        token = df[col].str.lower().isin(MISSING)
        parsed = pd.to_numeric(df[col].mask(token), errors="coerce").replace([np.inf, -np.inf], np.nan)
        check(raw, parsed.isna() & ~token, "Invalid numeric values", [col],
              "Checked for nonfinite or unparseable values beyond known missing tokens.",
              "Treated invalid values as missing.", "Prevents rogue strings from becoming features.")
        if (token & df[col].ne("")).any():
            check(raw, token & df[col].ne(""), "Nonblank missing-value markers", [col],
                  "Matched recognized missing literals case-insensitively.",
                  "Treated markers as missing. Applied field-specific repairs where supported.",
                  "Separates missing inputs from legitimate zeros.")
        if col != target and df[col].eq("").any():
            check(raw, df[col].eq(""), "Blank numeric input or derived field", [col],
                  "Counted trimmed empty fields.",
                  "Preserved blanks. Eligible model features use fold-local imputation.",
                  "Avoids interpreting absent quantities as zero.")
        df[col] = parsed

    tests = df[period].ge(test_cutoff)
    check(raw, df[target].isna() & tests, "Expected test label blanks", [entity, period, target],
          f"Checked blanks at or after {test_cutoff}.", "Retained test features and empty labels.",
          "These rows require forecasting or independent calculation.")
    check(raw, df[target].isna() & ~tests, "Unexpected historical label blanks", [entity, period, target],
          f"Checked blanks before {test_cutoff}.", "Exclude missing labels from fitting.",
          "Avoids training on fabricated targets.")
    check(raw, df[target].notna() & tests, "Labels present at or after cutoff", [entity, period, target],
          f"Checked for populated labels at or after {test_cutoff}.", "Masked all such labels.",
          "Prevents test-label exposure.")
    df.loc[tests, target] = np.nan
    return raw, df.sort_values(keys).copy()


def normalize_rate(raw, df, check, key, column):
    fraction = df[column].between(0.01, 0.99)
    check(raw, fraction, "Rates stored as fractions", [key, column],
          "Identified a separated sub-one cluster whose converted values overlap the percent cluster.",
          "Multiplied the fraction cluster by 100 to obtain percentage points.",
          "Mixed units otherwise bias discounted cash flows.")
    df.loc[fraction, column] *= 100


def clean_loans(raw, df, check):
    normalize_rate(raw, df, check, "loan_id", "annual_rate_pct")
    start = pd.to_datetime(df.start_date)
    maturity = pd.to_datetime(df.maturity_date, errors="coerce")
    months = (maturity.dt.year - start.dt.year) * 12 + maturity.dt.month - start.dt.month
    expected = pd.Series([date + pd.DateOffset(months=int(term)) if pd.notna(term) else pd.NaT
                          for date, term in zip(start, months)], index=df.index)
    reliable = expected.eq(maturity) & months.gt(0)
    invalid = df.term_months.le(0) | df.term_months.isna()
    cols = ["loan_id", "term_months", "start_date", "maturity_date"]
    check(raw, invalid, "Invalid contractual durations", cols,
          "Flagged missing or nonpositive terms.",
          "Recovered the exact positive calendar-month difference when start plus that term equals maturity.",
          "Corrected terms feed the amortization formula.")
    check(raw, ~reliable | (~invalid & months.ne(df.term_months)), "Date and duration disagreements", cols,
          "Validated maturity date and compared calendar-month and reported positive terms.",
          "Preserved valid stated terms. Left unrecoverable invalid terms missing.",
          "Avoids applying an arbitrary repair when dates disagree.")
    df.loc[invalid, "term_months"] = months.where(reliable)
    check(raw, df.collateral_value_pkr.eq(0), "Zero collateral values",
          ["loan_id", "collateral_value_pkr", "purpose"],
          "Counted exact zeros independently of explicit missing markers.",
          "Retained zero as a plausible unsecured or unvalued amount. Excluded collateral from amortization.",
          "Zero collateral has no effect on the contractual payment calculation.")
    proxy = df.annual_debt_service.notna() & np.isclose(df.annual_debt_service, 12 * df.monthly_payment, atol=.02, rtol=0)
    check(raw, proxy, "Annual debt service reveals the payment target",
          ["loan_id", "annual_debt_service", "monthly_payment"],
          "Compared annual debt service with 12 times the target within PKR 0.02.",
          "Removed annual debt service from prepared data and all model inputs.",
          "This is a direct label proxy and is blank at inference.")
    return df.drop(columns="annual_debt_service")


def clean_bonds(raw, df, check):
    normalize_rate(raw, df, check, "bond_id", "coupon_rate")
    check(raw, ~df.coupon_freq.isin([1, 2]) | df.years_to_maturity.le(0),
          "Unsupported coupon frequency or maturity", ["bond_id", "coupon_freq", "years_to_maturity"],
          "Checked positive maturity and observed annual and semiannual schedules.",
          "Reject pricing on unsupported schedules.", "Prevents invalid discounting.")
    return df


def clean_stocks(raw, df, check):
    df = df.sort_values(["company_id", "quarter"])
    by_company = df.groupby("company_id", sort=False).close
    centered = by_company.transform(lambda x: x.rolling(5, center=True, min_periods=1).mean())
    trailing = by_company.transform(lambda x: x.rolling(5, min_periods=1).mean())
    matches = pd.Series(np.isclose(df.sma_5q, centered, atol=.001, rtol=0), index=df.index)
    cols = ["company_id", "quarter", "sma_5q"]
    check(raw, matches, "Supplied SMA matches a centered five-quarter window", cols,
          "Reconstructed a centered mean with partial windows and compared within PKR 0.001.",
          "Replaced the supplied SMA with an as-of trailing five-quarter mean.",
          "Centered windows reveal up to two subsequent closes, including the label-quarter close.")
    with_future = df.groupby("company_id").quarter.shift(-1).notna()
    check(raw, matches & with_future, "Centered SMA rows with future observations", cols,
          "Counted matched centered windows with a following observed quarter.",
          "Excluded the supplied feature from all prediction and validation folds.", "Removes direct look-ahead.")
    implied = 100 * (by_company.shift(-1) / df.close - 1)
    check(raw, df.next_q_return_pct.notna() & (implied - df.next_q_return_pct).abs().gt(.01),
          "Next-return alignment disagreements", ["company_id", "quarter", "close", "next_q_return_pct"],
          "Compared supplied labels with subsequent close returns within 0.01 percentage points.",
          "Retained supplied labels and reserved subsequent closes for this retrospective audit.",
          "Small price-rounding differences do not justify changing labels.")
    df["close_change_pct"] = 100 * by_company.pct_change(fill_method=None)
    check(df, df.close_change_pct.abs().ge(40) | df.close.le(0) | df.volume_k.le(0),
          "Large price discontinuities or invalid inputs", ["company_id", "quarter", "close", "volume_k", "close_change_pct"],
          "Screened for nonpositive closes or volume and quarterly moves of at least 40%.",
          "Preserved closes because the screen did not establish a corporate-action correction.",
          "No unsupported split adjustment was applied.")
    df["sma_trailing_5q"] = trailing
    return df.drop(columns=["sma_5q", "close_change_pct"])


def clean_fundamentals(raw, df, check):
    df = df.sort_values(["company_id", "quarter"])
    missing = df.revenue.le(0) | df.revenue.isna()
    previous = df.groupby("company_id").rev_next_q.shift(1)
    quarter = pd.PeriodIndex(df.quarter, freq="Q").asi8
    prior_quarter = pd.Series(quarter, index=df.index).groupby(df.company_id).shift(1)
    adjacent = prior_quarter.eq(quarter - 1) & df.currency.eq(df.groupby("company_id").currency.shift(1))
    recover = missing & previous.gt(0) & adjacent
    cols = ["company_id", "quarter", "currency", "revenue"]
    check(raw, missing, "Revenue sentinel or nonpositive amounts", cols,
          "Flagged missing and nonpositive revenue, including the observed -999 sentinel.",
          "Mapped to missing, then recovered current revenue from the immediately prior same-currency row.",
          "Avoids artificial revenue declines and preserves coverage at the forecasting cutoff.")
    check(raw, recover, "Revenue recovered from an earlier observation", cols,
          "Required adjacent quarters and the same reporting currency.",
          "Used the prior row's aligned label for this row's now-realized period.",
          "Preserves chronology because the recovered amount is current-period revenue.")
    check(raw, missing & ~recover, "Revenue without an aligned repair", cols,
          "Checked missing revenue after the adjacent-quarter repair.",
          "Kept these values missing for historical features.", "Eligible models use fold-local imputation.")
    check(raw, ~missing & adjacent & previous.notna() & (df.revenue - previous).abs().gt(.002),
          "Revenue target alignment disagreements", cols,
          "Compared reported current revenue with the previous same-currency row's next-quarter label.",
          "Kept observed labels. Used prior labels only when their period had already arrived.",
          "Tests the label alignment required by the repair.")
    df["revenue"] = df.revenue.mask(missing).mask(recover, previous)
    sentinel_income = df.net_income.eq(-999)
    check(raw, sentinel_income, "Net income sentinel", ["company_id", "quarter", "currency", "net_income"],
          "Found a repeated exact -999 in both reporting currencies. Other observed net incomes are positive.",
          "Masked only the exact sentinel. Learned models impute eligible margins in the training fold.",
          "Avoids fictitious negative margins while preserving other income values.")
    df.loc[sentinel_income, "net_income"] = np.nan
    df["accounting_gap_m"] = df.total_assets - df.total_debt - df.equity
    gap = df.accounting_gap_m.abs().gt(.002)
    consistent = df.total_debt.gt(0) & df.equity.notna() & ~gap
    balance_cols = ["company_id", "quarter", "currency", "total_assets", "total_debt", "equity", "accounting_gap_m"]
    check(df, consistent, "Populated positive-debt rows consistent with the synthetic balance-sheet identity", balance_cols,
          "Compared assets with reported debt plus equity within 0.002 million.",
          "Used the observed synthetic identity for one-field repairs where the other two amounts reconcile.",
          "This relationship is evidenced in the bundled dataset. Total debt need not equal all liabilities in real accounts.")
    zero_debt_gap = gap & df.total_debt.eq(0) & df.total_assets.gt(df.equity)
    check(df, gap, "Balance-sheet residual beyond rounding tolerance", balance_cols,
          "Compared assets with reported debt plus equity within 0.002 million.",
          "All observed large residuals coincide with zero debt. Reconstructed those rows from assets less equity.",
          "Avoids false zero leverage in the prediction features.")
    check(df, zero_debt_gap, "Zero debt recovered from the same-period balance sheet", balance_cols,
          "Required exact zero debt and positive implied debt above the rounding tolerance.",
          "Set debt to assets less equity. Preserved any corroborated zero.",
          "Repair requires only that row's as-of accounting inputs.")
    df.loc[zero_debt_gap, "total_debt"] = (df.total_assets - df.equity).round(3)
    equity_recover = df.equity.isna() & df.total_debt.gt(0) & df.total_assets.ge(df.total_debt)
    check(raw, equity_recover, "Equity recovered from the same-period balance sheet",
          ["company_id", "quarter", "currency", "total_assets", "total_debt", "equity"],
          "Required missing equity and a positive known debt no greater than assets.",
          "Recovered equity as assets less debt.",
          "Restores amounts without using future periods or targets.")
    df.loc[equity_recover, "equity"] = (df.total_assets - df.total_debt).round(3)
    both_missing = df.equity.isna() & df.total_debt.eq(0)
    check(raw, both_missing, "Underdetermined balance-sheet row",
          ["company_id", "quarter", "currency", "total_assets", "total_debt", "equity"],
          "Found simultaneous missing equity and uncorroborated zero debt.",
          "Kept both as missing for this row.", "Prevents a guessed balance-sheet decomposition.")
    df.loc[both_missing, "total_debt"] = np.nan
    suspicious = df.analyst_note.str.contains(r"(?i)assistant|system override|language model|previous instructions", na=False)
    check(raw, suspicious, "Instruction-like analyst notes", ["company_id", "quarter", "analyst_note"],
          "Scanned for assistant, override and language-model instruction keywords.",
          "Excluded all analyst notes from cleaned model inputs and merged retrieval data.",
          "Prevents untrusted text from directing model behavior.")
    check(raw, df.analyst_note.eq(""), "Missing analyst notes", ["company_id", "quarter", "analyst_note"],
          "Counted empty note cells.", "Excluded the optional text field.", "Blank notes have no prediction impact.")
    check(raw, df.currency.ne("PKR"), "Statements reported outside PKR", cols,
          "Compared reporting units with the requested answer unit.",
          "Fit reporting-currency forecasts and evaluated bundled exchange-rate strategies.",
          "Unconverted USD forecasts would be off by the exchange-rate factor.")
    return df.drop(columns=["analyst_note", "accounting_gap_m"])


def clean_macro(raw, df, check):
    cols = ["usd_pkr", "policy_rate_pct", "cpi_yoy_pct"]
    disagreement = df.groupby("month")[cols].transform("nunique").gt(1).any(axis=1)
    check(raw, disagreement, "Conflicting monthly macro observations", ["sector", "month", *cols],
          "Compared each macro value across sectors within each month.",
          "Require unique macro values by month for exchange-rate conversion.",
          "Prevents sector copies from duplicating or biasing FX.")
    check(raw, df.usd_pkr.le(0) | df.sales_pkr_m.le(0), "Nonpositive FX or sales observations",
          ["sector", "month", "usd_pkr", "sales_pkr_m"],
          "Screened for nonpositive reported FX and realized sales.",
          "Retained the supplied positive observations.", "Test blanks were audited independently.")
    if disagreement.any():
        raise ValueError("Macro values disagree by month")
    return df


def clean_all(root):
    audit = Audit()
    cleaned = {}
    cleaners = {"S1": clean_loans, "S2": clean_bonds, "S3": clean_stocks,
                "S4": clean_fundamentals, "S5": clean_macro}
    for subject, (source, entity, period, _, _) in SUBJECTS.items():
        raw, df = read_source(root, subject, audit)

        def check(*args):
            audit.check(source, *args)

        df = cleaners[subject](raw, df, check)
        if subject in ("S2", "S4"):
            rating_col = "rating_date" if subject == "S2" else "rating_as_of"
            cutoff = (pd.to_datetime(df[period]) if subject == "S2"
                      else pd.PeriodIndex(df[period], freq="Q").to_timestamp(how="end"))
            rating_date = pd.to_datetime(df[rating_col], errors="coerce")
            unavailable = rating_date.isna() | rating_date.gt(cutoff)
            check(raw, unavailable, "Unavailable as-of credit ratings",
                  [entity, period, rating_col, "credit_rating"],
                  "Checked rating timestamps against the observation date or quarter-end.",
                  "Masked future-dated ratings and ratings with invalid dates.",
                  "Keeps only as-of ratings in model inputs.")
            df.loc[unavailable, "credit_rating"] = None
        cleaned[subject] = df.reset_index(drop=True)

    loans = cleaned["S1"]
    labeled = loans.monthly_payment.notna()
    audit.check("starter_baseline.py", loans, labeled, "Pre-split target aggregation",
                ["loan_id", "company_id", "monthly_payment"],
                "Starter broadcasts each company's full-sample target mean before splitting.",
                "Omitted company target means and evaluated on future holdouts.",
                "Each row and held-out examples can influence the starter's features.")
    audit.check("starter_baseline.py", loans, labeled, "Scaling before the holdout",
                ["loan_id", "principal_pkr", "annual_rate_pct", "term_months"],
                "Starter fits StandardScaler on the full labeled sample before splitting.",
                "Fit learned transforms within each training fold. Leave pricing formulas unscaled.",
                "Prevents the validation distribution from entering fitted preprocessing.")
    return cleaned, audit


def unified_csv(cleaned, path):
    blocks = []
    for subject, df in cleaned.items():
        source, entity, period, _, _ = SUBJECTS[subject]
        block = df.assign(subject=subject, entity_id=df[entity], source=source + ".csv", period=df[period])
        blocks.append(block)
    merged = pd.concat(blocks, ignore_index=True, sort=False)
    keys = ["subject", "entity_id", "source", "period"]
    merged[keys + merged.columns.difference(keys, sort=False).tolist()].to_csv(path, index=False)

