import os
import numpy as np
import pandas as pd
from dotenv import load_dotenv
from pymongo import MongoClient
from sklearn.ensemble import IsolationForest, AdaBoostClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import precision_recall_fscore_support, average_precision_score
from xgboost import XGBClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, "..", "backend", ".env"))

db = MongoClient(os.environ["MONGO_URI"])[os.environ.get("MONGO_DB", "test")]

# ── 1. Load completed sessions (summary fields are filled when a session ends)
docs = list(db.sessions.find(
    {"is_active": False, "avg_confidence": {"$ne": None}}, {"_id": 0}
))
df = pd.json_normalize(docs)
print(f"Completed sessions: {len(df)}")

# ── 2. Feature vector per session (duration_s is excluded on purpose:
#       --fast mode makes it meaningless)
df["retry_per_event"] = df["retry_count_total"] / df["total_events"]
df["low_conf_frac"]   = df["low_quality_event_count"] / df["total_events"]
FEATURES = [
    "total_events", "avg_confidence", "success_rate",
    "retry_per_event", "low_conf_frac",
    "avg_processing_latency_ms", "avg_response_latency_ms",
    "event_type_counts.voice_command", "event_type_counts.gesture",
]
X_all = df[FEATURES].fillna(df[FEATURES].median())

# ── 3. Join ground-truth labels (used for evaluation only, never as features)
labels = pd.read_csv(os.path.join(HERE, "labels.csv")).drop_duplicates("session_id")
lab = df[["session_id"]].merge(labels, on="session_id", how="inner")
mask = df["session_id"].isin(lab["session_id"])
X = X_all[mask.values].reset_index(drop=True)
y = lab.set_index("session_id").loc[df.loc[mask, "session_id"], "is_anomaly"].values
print(f"Labelled sessions: {len(y)} ({int(y.sum())} anomalous)")

# ── 4. Evaluate three models
lines = []
def report(name, pred, score):
    p, r, f, _ = precision_recall_fscore_support(y, pred, average="binary", zero_division=0)
    line = (f"{name:16s} precision={p:.2f} recall={r:.2f} "
            f"F1={f:.2f} PR-AUC={average_precision_score(y, score):.2f}")
    print(line); lines.append(line)

# unsupervised: fitted on all completed sessions, never sees labels
iso = IsolationForest(n_estimators=200, contamination=0.08, random_state=42).fit(X_all)
iso_score = -iso.score_samples(X)
report("IsolationForest", (iso.predict(X) == -1).astype(int), iso_score)

# supervised: 5-fold stratified cross-validation, so every prediction is out-of-fold
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
for name, model in [
    ("AdaBoost", AdaBoostClassifier(n_estimators=200, random_state=42)),
    ("XGBoost", XGBClassifier(n_estimators=200, max_depth=3, learning_rate=0.1, eval_metric="logloss")),
]:
    prob = cross_val_predict(model, X, y, cv=cv, method="predict_proba")[:, 1]
    report(name, (prob >= 0.5).astype(int), prob)

with open(os.path.join(HERE, "results.txt"), "w") as f:
    f.write(f"Labelled sessions: {len(y)} ({int(y.sum())} simulated anomalies)\n")
    f.write("\n".join(lines) + "\n")

# ── 5. Score every completed session with the unsupervised model and store it
scores = -iso.score_samples(X_all)
flags = iso.predict(X_all) == -1
db.session_scores.delete_many({})
db.session_scores.insert_many([
    {"session_id": sid, "anomaly_score": float(s), "is_anomaly": bool(fl)}
    for sid, s, fl in zip(df["session_id"], scores, flags)
])
print(f"Wrote {len(df)} rows to session_scores ({int(flags.sum())} flagged)")