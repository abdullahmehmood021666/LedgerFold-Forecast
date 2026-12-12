# Data dictionary
All data is synthetic. Questions are in `questions.csv`; answers are numeric only. Submit `submission.csv` (question_id, answer).
Amounts in `fundamentals.csv` are in millions of the reporting `currency`. Questions state the unit they want.

| File | Subject | Key columns | Target (blank for test rows) |
|---|---|---|---|
| loans.csv | S1 Time value of money | loan_id, company_id, principal_pkr, annual_rate_pct, term_months, start_date, maturity_date | monthly_payment |
| bonds.csv | S2 Bonds & interest rates | bond_id, company_id, coupon_rate (% p.a.), coupon_freq, years_to_maturity, benchmark_yield_pct, credit_rating | price_per_100 |
| stock_prices.csv | S3 Returns and risk | company_id, quarter, close, volume_k, sma_5q (5-quarter simple moving average) | next_q_return_pct |
| fundamentals.csv | S4 Financial statements & ratios | company_id, quarter, revenue, cogs, net_income, total_assets, total_debt, equity, currency, credit_rating | rev_next_q |
| macro_sector_sales.csv | S5 Forecasting & regression | month, sector, usd_pkr, policy_rate_pct, cpi_yoy_pct | sales_pkr_m |

Data ends at 2023Q4 / 2023-12 for history. Test questions ask about 2024Q1, 2024 months, 2024Q1-start loans and 2024-03-31 bonds.
