import pandas as pd, numpy as np
from sklearn.neighbors import KNeighborsRegressor
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_squared_error

df = pd.read_csv("loans.csv")
df = df[df.monthly_payment.notna()].copy()
df["company_id"] = df["company_id"].astype(str).str.strip()

df["company_avg_payment"] = df.groupby("company_id")["monthly_payment"].transform("mean")
cols = ["principal_pkr", "annual_rate_pct", "term_months", "company_avg_payment"]
X = df[cols].apply(pd.to_numeric, errors="coerce").fillna(0)
X = StandardScaler().fit_transform(X)
y = df["monthly_payment"]

X_tr, X_va, y_tr, y_va = train_test_split(X, y, test_size=0.2, random_state=0)
m = KNeighborsRegressor(n_neighbors=3).fit(X_tr, y_tr)
print("validation RMSE:", mean_squared_error(y_va, m.predict(X_va)) ** 0.5)
