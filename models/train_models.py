"""models/train_models.py
Trains two XGBoost models on synthetic days and compares each to a simple baseline.
Run from the project root:  python models/train_models.py
"""
import os, sys
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, roc_auc_score
from xgboost import XGBRegressor, XGBClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "simulator"))
sys.path.insert(0, HERE)
from generate_day import generate_day
from tree_model import export_trees

N_DAYS = 400
VISIT_CODE = {"new": 0, "follow_up": 1, "emergency": 2}
DUR_FEATURES = ["visit_code", "age", "complaints", "arrival_time"]
NS_FEATURES = ["lead_days", "prev_no_shows", "day_of_week", "age", "visit_code", "scheduled_time"]


def build_dataset(n_days):
    days = []
    for k in range(n_days):
        d = generate_day(seed=1000 + k)
        d["day"] = k
        days.append(d)
    df = pd.concat(days, ignore_index=True)
    df["visit_code"] = df["visit_type"].map(VISIT_CODE)
    return df


def split_by_day(df, test_share=0.25):
    """Split by whole days so train and test never share a day."""
    cut = int(df["day"].max() * (1 - test_share))
    return df[df["day"] <= cut], df[df["day"] > cut]


def train_duration(df):
    seen = df[~df["no_show"]]
    tr, te = split_by_day(seen)
    model = XGBRegressor(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8)
    model.fit(tr[DUR_FEATURES], tr["duration"])
    pred = model.predict(te[DUR_FEATURES])
    naive = te["visit_type"].map(tr.groupby("visit_type")["duration"].mean())
    mae, mae_naive = mean_absolute_error(te["duration"], pred), mean_absolute_error(te["duration"], naive)
    print(f"Duration MAE : model {mae:.2f} min | visit-type average {mae_naive:.2f} min "
          f"| improvement {100 * (1 - mae / mae_naive):.1f}%")
    return model


def train_no_show(df):
    appts = df[df["patient_type"] == "appointment"].copy()
    appts["no_show"] = appts["no_show"].astype(int)
    tr, te = split_by_day(appts)
    model = XGBClassifier(n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8)
    model.fit(tr[NS_FEATURES].astype(float), tr["no_show"])
    prob = model.predict_proba(te[NS_FEATURES].astype(float))[:, 1]
    auc = roc_auc_score(te["no_show"], prob)
    top = te.assign(p=prob).nlargest(int(len(te) * 0.2), "p")
    print(f"No-show AUC  : {auc:.3f} (0.5 = random)")
    print(f"Overall no-show rate {te['no_show'].mean():.1%} | in the riskiest 20% of patients "
          f"{top['no_show'].mean():.1%}")
    return model


if __name__ == "__main__":
    data = build_dataset(N_DAYS)
    print(f"{len(data)} patient rows from {N_DAYS} simulated days\n")
    dur_model = train_duration(data)
    ns_model = train_no_show(data)
    out = HERE
    export_trees(dur_model, os.path.join(out, "duration_model.json"), "regression")
    export_trees(ns_model, os.path.join(out, "no_show_model.json"), "binary")
    print("\nSaved duration_model.json and no_show_model.json")