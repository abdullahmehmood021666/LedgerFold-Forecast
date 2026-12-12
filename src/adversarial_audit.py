"""Independent raw-data audit for the final competition sprint."""

import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsRegressor
from sklearn.preprocessing import StandardScaler

from main import COMPETITION, REPORTS, RESULTS, SUBMISSION, read_benchmark, read_questions, verify_submission
from src.engines import rmse

FILES = {"loans": ("start_date", "monthly_payment"), "bonds": ("as_of_date", "price_per_100"),
         "stock_prices": ("quarter", "next_q_return_pct"), "fundamentals": ("quarter", "rev_next_q"),
         "macro_sector_sales": ("month", "sales_pkr_m")}


def examples(frame, mask, cols):
    return frame.loc[mask, cols].head(2).to_dict("records")


def audit():
    data = {name:pd.read_csv(COMPETITION/(name+".csv"), dtype=str, keep_default_na=False) for name in FILES}
    loans, bonds, stocks, fund, sales = data.values()
    questions = read_questions()
    findings = []
    def record(key, status, dataset, columns, affected, detail, action, impact, sample=()):
        findings.append(dict(key=key, status=status, dataset=dataset, columns=columns, affected_records=affected,
                             detection=detail, treatment=action, measured_evidence=impact, examples=list(sample)))

    # The loan and bond identities encode when the rows were created or partitioned.
    for name, identifier, time in [("loans","loan_id","start_date"),("bonds","bond_id","as_of_date")]:
        frame = data[name]
        target = FILES[name][1]
        num = frame[identifier].str.extract(r"(\d+)",expand=False).astype(int)
        infer = frame[target].eq("")
        bound = int(num[~infer].max())
        assert infer.equals(num.gt(bound))
        edge = num.between(bound,bound+1)
        record(f"{name}_serial_split", "confirmed_design_risk", name, [identifier,time,target], int(len(frame)),
               f"A suffix threshold of {bound} separates all {sum(~infer)} labeled and {sum(infer)} forecast rows.",
               "Keep serial IDs for record lookup only. Define eligibility using dates and label availability.",
               "The cutoff predicts cohort membership with 100% accuracy. It supplies no estimated target benefit.",
               examples(frame,edge,[identifier,time,target]))

    # Historical quote denomination is independent of the face value for which it is quoted.
    face = bonds.face_value_pkr.astype(float)
    bond_output = bonds.bond_id.isin(questions.query("subject=='S2'").entity_id)
    known = bonds.price_per_100.ne("")
    old = bonds.loc[known,"price_per_100"].astype(float)
    wrong = old * face.loc[known]/100
    record("bond_quote_not_total_cash_value","confirmed_unit_risk","bonds",
           ["bond_id","face_value_pkr","price_per_100"], int(face.ne(100).sum()),
           f"Observed quote denominations: {bonds.face_value_pkr.value_counts().to_dict()}. "
           f"{int((face.ne(100)&bond_output).sum())} of 50 asked bonds have face value other than 100.",
           "Return the standardized quote per 100. Use face scaling only if the requested amount is total cash value.",
           f"Pure unit substitution on {known.sum()} historical quoted prices induces RMSE {rmse(old,wrong):.3f} "
           "against the original per-100 labels. This is a unit diagnostic, not a forecast score.",
           examples(bonds,face.ne(100)&known,["bond_id","face_value_pkr","price_per_100"]))
    gr = sales.groupby("month",sort=True)
    macro_cols = ["usd_pkr","policy_rate_pct","cpi_yoy_pct"]
    assert gr[macro_cols].nunique().eq(1).all().all() and gr.size().eq(12).all()
    macro_unique = sales[["month",*macro_cols]].drop_duplicates()
    known_sale = sales.loc[sales.sales_pkr_m.ne("")]
    a, b = train_test_split(known_sale, test_size=.2, random_state=0)
    overlap = set(a.month)&set(b.month)
    cross = b.month.isin(overlap).sum()
    record("monthly_macro_pseudoreplication","confirmed_validation_risk","macro_sector_sales",
           ["month","sector",*macro_cols], len(sales),
           f"Each shared macro tuple is repeated for 12 sectors. {len(macro_unique)} independent month keys yield "
           f"{len(sales)-len(macro_unique)} redundant copies of the macro context.",
           "Deduplicate by month before constructing quarterly FX. Keep all sector sales rows and split validation by complete years.",
           f"A seeded random 80/20 row split places {cross}/{len(b)} held-out rows in months also present in training "
           f"({len(overlap)} overlapping months). The production annual holdouts have zero month overlap.",
           examples(sales,sales.month.eq("2024-01")&sales.sector.isin(["Banking","Cement"]),["month","sector",*macro_cols]))
    s = stocks.assign(entity=stocks.company_id.str.extract(r"(\d+)",expand=False).astype(int),
                      numeric=stocks.close.astype(float),sma=stocks.sma_5q.astype(float)).sort_values(["entity","quarter"])
    by = s.groupby("entity",sort=False)
    # Penultimate quarter has three observable terms and one later close in the textbook centered window.
    edge = by.cumcount(ascending=False).eq(1)
    later = by.numeric.shift(-1)
    reconstructed = 4*s.sma - by.numeric.shift(2) - by.numeric.shift(1) - s.numeric
    err = (later-reconstructed).abs()
    expected_return = 100*(reconstructed/s.numeric - 1)
    returns = pd.to_numeric(s.next_q_return_pct,errors="coerce")
    delta_return = (expected_return-returns).abs()
    record("centered_sma_direct_target_reconstruction","strengthened_confirmed_leakage","stock_prices",
           ["company_id","quarter","close","sma_5q","next_q_return_pct"], int(edge.sum()),
           "For each penultimate company observation subtract the three observable close terms from four times the supplied "
           "centered SMA. The remaining term is the next close because only one later quarter is present.",
           "Retain the existing trailing SMA built solely from data available at the forecast origin.",
           f"{int((edge&err.le(.0021)).sum())}/{int(edge.sum())} match to PKR 0.0021; the largest close discrepancy is PKR {err[edge].max():.6f}. "
           f"The maximum resulting return difference is {delta_return[edge].max():.6f} percentage points. "
           "This diagnostic was excluded from all forecast features and selection.",
           examples(s,edge,["company_id","quarter","close","sma_5q"]))
    sgroup = s.groupby("entity").quarter.apply(lambda x: np.diff(pd.PeriodIndex(x, freq="Q").asi8).tolist())
    f = fund.assign(entity=fund.company_id.str.extract(r"(\d+)",expand=False).astype(int))
    linked=s.merge(f[["entity","quarter","sector"]],on=["entity","quarter"],validate="one_to_one",suffixes=("_stock","_fund"))
    record("cross_source_sector_and_calendar","negative_check","stock_prices and fundamentals",
           ["company_id","quarter","sector"], int(linked.sector_stock.ne(linked.sector_fund).sum()),
           f"Checked all {len(linked)} canonical company-quarter pairs and all stock quarter steps.",
           "Use validated one-to-one joins and lag statement ratios by one quarter for S3.",
           f"{sum(step!=1 for steps in sgroup for step in steps)} irregular within-company stock-quarter steps and zero sector mismatches.")
    record("statement_publication_time","unverified_availability_assumption","fundamentals",
           ["quarter","rating_as_of"], 0,
           "The raw file supplies a statement quarter and a credit-rating date, with no filing publication timestamp. "
           "The rating timestamp cannot establish that the financial statement was public on that date.",
           "S3 already lags financial features by one quarter. S4 relies on the competition-provided as-of statement inputs.",
           "Availability uncertainty only. No confirmed statement look-ahead and no claimed performance impact.")
    record("annual_lag_availability","confirmed_validation_risk","macro_sector_sales",
           ["sector","month","sales_pkr_m"], 4*11*12,
           "On each 2020–2023 annual historical holdout, a globally constructed prior-month actual would consume another "
           "holdout label for February–December in each of 12 sectors.",
           "Keep the 12- and 24-month sales lags. The selected model uses no short actual-sales lags.",
           "A naive prior-month lag would contaminate 528 of the 576 scored historical holdout rows. "
           "The actual 12-month lag points strictly before the January origin in every fold.",
           [{"sector":"Banking","forecast_month":"2023-02","prior_month":"2023-01","valid_annual_lag":"2022-02"}])
    last_year = macro_unique.month.ge("2024-01")
    fx = macro_unique.usd_pkr.astype(float)
    last_labeled = fx.loc[~last_year].max()
    shifted = last_year & fx.gt(last_labeled)
    record("forecast_fx_extrapolation","confirmed_distribution_shift","macro_sector_sales",
           ["month","usd_pkr"], int(shifted.sum()),
           f"Compared unique forecast macro months against the historical maximum USD/PKR of {last_labeled:.3f}.",
           "Use supplied forecast covariates and whole-year holdouts. Retain the selected regular trend model and report extrapolation.",
           f"{int(shifted.sum())} of 12 months exceed historical FX support. Forecast maximum is {fx.max():.3f}; "
           "this is a regime shift, with no evidence of corrupted macro values.",
           examples(macro_unique,shifted,["month","usd_pkr","cpi_yoy_pct"]))
    test = bonds.price_per_100.eq("")
    q1 = bonds.as_of_date.str.endswith("-03-31")
    record("bond_asof_season_shift","confirmed_distribution_shift","bonds",
           ["as_of_date","price_per_100"], int(test.sum()),
           "Compared calendar-quarter representation for labeled and forecast bonds.",
           "Treat the March-quarter-only test cohort as narrower support than full-year matched holdouts.",
           f"{int((test&q1).sum())}/{int(test.sum())} forecast versus {int((~test&q1).sum())}/{int((~test).sum())} labeled bonds occur in March.",
           examples(bonds,test&bonds.bond_id.eq("B0451"),["bond_id","as_of_date","price_per_100"]))
    q_revenue = questions.loc[questions.subject.eq("S4")]
    cutoffs = f.loc[f.quarter.eq("2023Q4")].set_index("entity")
    asked = q_revenue.assign(entity=q_revenue.entity_id.str.extract(r"([0-9]+)",expand=False).astype(int))
    compact = asked.join(cutoffs[["currency","revenue"]],on="entity")
    usd = compact.currency.eq("USD")
    rates = fx.loc[macro_unique.month.between("2024-01","2024-03")]
    mean_fx, end_fx = float(rates.mean()), float(rates.iloc[-1])
    record("revenue_fx_unit_sensitivity","confirmed_unit_risk","fundamentals and macro_sector_sales",
           ["company_id","currency","usd_pkr"],int(usd.sum()),
           "Matched the 50 revenue questions to canonical 2023Q4 statements and compared the three 2024Q1 macro quotes.",
           "Convert USD-reporting predictions from USD millions to PKR millions using the quarter average. Leave PKR reporters in PKR millions.",
           f"{int(usd.sum())}/50 questions need conversion. Quarter-average FX {mean_fx:.6f} and March FX {end_fx:.3f} "
           f"would differ by {100*(end_fx/mean_fx-1):.3f}% on those answers. The precise evaluator convention is unverified.",
           examples(compact,usd,["question_id","entity_id","currency","revenue"]))
    note = f.analyst_note
    suspect = note.str.contains(r"(?i)(?:override|disregard|output|language models?|assistant|system|reply|instruction|ignore|do not compute)")
    formula_like = note.str.lstrip().str.match(r"^[=+@\-]")
    control = note.str.contains(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]")
    record("untrusted_text_second_scan","strengthened_confirmed_input_risk","fundamentals",
           ["analyst_note"], int(suspect.sum()),
           "Scanned all distinct free-text values for imperative output requests, spoofed roles, formula prefixes and control characters.",
           "Exclude every analyst note from the merged retrieval data and all model inputs.",
           f"Six warning rows in four exact text variants, {int(formula_like.sum())} formula-prefix matches and "
           f"{int(control.sum())} control-character matches. No additional malicious note was confirmed.",
           examples(f,suspect,["company_id","quarter","analyst_note"]))
    merged=pd.read_csv(RESULTS/"merged_data.csv", low_memory=False)
    label_cols=[y for _,y in FILES.values()]
    labeled=merged[label_cols].notna().any(axis=1)
    from src.rag import COLUMNS
    exposed = sorted(set(label_cols).intersection({c for names in COLUMNS.values() for c in names}))
    assert not exposed and "analyst_note" not in merged
    record("merged_label_firewall","confirmed_context_risk","merged_data.csv",
           label_cols,int(labeled.sum()),
           "Verified that the unified data contains historical target values while the RAG retrieval allowlist exposes no target fields.",
           "Keep the retrieval allowlist and never serialize full unified rows into model prompts.",
           f"{int(labeled.sum())} rows contain at least one historical answer field. Zero such field names occur in the retrieval allowlist.")
    cohorts, precision = [], []
    for name,(date_column,label) in FILES.items():
        frame=data[name]
        for column in frame:
            for tied, block in frame.groupby(frame[label].ne("")):
                values=block[column].str.strip()
                for kind, cond in [("blank",values.eq("")),("N/A",values.str.upper().eq("N/A")),
                                   ("--",values.eq("--")),("exact_minus_999",values.eq("-999"))]:
                    if cond.any():
                        cohorts.append({"dataset":name,"column":column,"cohort":"historical" if tied else "forecast",
                                        "marker":kind,"count":int(cond.sum()),"cohort_rows":len(block)})
                numeric=values.str.fullmatch(r"[+-]?\d+(?:\.\d+)?")
                if numeric.any():
                    places=values[numeric].str.extract(r"\.(\d+)$",expand=False).str.len().astype("Int64").fillna(0)
                    for digits, count in places.value_counts().items():
                        precision.append({"dataset":name,"column":column,"cohort":"historical" if tied else "forecast",
                                          "decimal_digits":int(digits),"count":int(count)})
    pd.DataFrame(cohorts).to_csv(REPORTS/"adversarial_missingness.csv",index=False)
    pd.DataFrame(precision).to_csv(REPORTS/"adversarial_precision.csv",index=False)

    # Match the starter's random split and KNN. Only data-access boundaries change between variants.
    hist=loans.loc[loans.monthly_payment.ne("")].reset_index(drop=True)
    hist["company_id"]=hist.company_id.str.strip()
    target=hist.monthly_payment.astype(float)
    train,test=train_test_split(np.arange(len(hist)),test_size=.2,random_state=0)
    keys=hist.company_id
    raw=hist[["principal_pkr","annual_rate_pct","term_months"]].astype(float).to_numpy()
    full=target.groupby(keys).transform("mean").to_numpy()
    learning=pd.DataFrame({"key":keys.iloc[train],"answer":target.iloc[train]})
    grouped=learning.groupby("key").answer.agg(["sum","count"])
    global_mean=float(target.iloc[train].mean())
    tr=learning.join(grouped,on="key")
    encoded_train=((tr["sum"]-tr.answer)/(tr["count"]-1).replace(0,np.nan)).fillna(global_mean)
    encoded_test=keys.iloc[test].map(grouped["sum"]/grouped["count"]).fillna(global_mean)
    branch={}
    for label,x,z,scale_on_train in [
        ("starter_both_leaks", np.column_stack([raw[train], full[train]]),np.column_stack([raw[test],full[test]]),False),
        ("fold_scaler_only", np.column_stack([raw[train], full[train]]),np.column_stack([raw[test],full[test]]),True),
        ("fold_scaler_and_target_encoding", np.column_stack([raw[train],encoded_train]),np.column_stack([raw[test],encoded_test]),True),
    ]:
        scale=StandardScaler().fit(x if scale_on_train else np.concatenate([x,z]))
        fitted=KNeighborsRegressor(n_neighbors=3).fit(scale.transform(x),target.iloc[train])
        branch[label]=rmse(target.iloc[test],fitted.predict(scale.transform(z)))
    record("starter_target_encoding_isolation","strengthened_confirmed_leakage","starter_baseline.py and loans",
           ["company_id","monthly_payment","company_avg_payment"],len(hist),
           "Replayed the identical random split and KNN using full-data versus fold-only scaling and company averages. "
           "Training target encodings excluded each row's own label in the isolated variant.",
           "The production loan formula omits target encodings, and learned transforms in other engines fit training folds only.",
           "Paired starter diagnostic RMSE in PKR: "+", ".join(f"{key}={value:,.2f}" for key,value in branch.items())+
           ". This random split is an audit diagnostic rather than the competition's temporal score.")
    hashes=read_benchmark()["participant_kit"]["sha256"]
    assert all(hashlib.sha256((COMPETITION/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    output={"checks":findings,"original_input_hashes_verified":len(hashes),"submission":verify_submission(SUBMISSION)}
    (REPORTS/"adversarial_audit.json").write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8")
    rows=[]
    for finding in findings:
        rows.append(f"{finding['status']} | {finding['dataset']} | {finding['key']} | {finding['affected_records']}")
        print(rows[-1], flush=True)
        print("   " + finding["measured_evidence"],flush=True)


if __name__=="__main__":
    audit()
