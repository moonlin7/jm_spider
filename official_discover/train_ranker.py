"""Baseline ranker training using weak supervision dataset."""
from __future__ import annotations

import argparse
import json
import logging
from typing import List

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

FEATURE_KEYS = ["hotline_400", "company_name", "icp", "uscc", "anti_fraud_statement"]


def load_dataset(path: str) -> List[dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            rows.append(json.loads(line))
    return rows


def to_features(sample: dict) -> dict:
    features = {}
    feats = sample.get("features", {})
    for key in FEATURE_KEYS:
        features[f"has_{key}"] = 1 if feats.get(key) else 0
    features["score_hint"] = sample.get("score", 0)
    return features


def train_model(dataset_path: str, model_out: str = "model.pkl") -> None:
    try:
        from sklearn.feature_extraction import DictVectorizer  # type: ignore
        from sklearn.linear_model import LogisticRegression  # type: ignore
        from sklearn.metrics import roc_auc_score  # type: ignore
        from sklearn.model_selection import train_test_split  # type: ignore
        import joblib  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise ImportError("scikit-learn and joblib are required for training") from exc

    data = load_dataset(dataset_path)
    X = [to_features(row) for row in data]
    y = [1 if row.get("label") == "official_high_conf" else 0 for row in data]
    if not X:
        raise ValueError("Dataset is empty")
    vec = DictVectorizer()
    X_vec = vec.fit_transform(X)
    X_train, X_val, y_train, y_val = train_test_split(X_vec, y, test_size=0.2, random_state=42)
    clf = LogisticRegression(max_iter=200)
    clf.fit(X_train, y_train)
    val_probs = clf.predict_proba(X_val)[:, 1]
    auc = roc_auc_score(y_val, val_probs)
    logger.info("Validation AUC: %.4f", auc)
    joblib.dump({"model": clf, "vectorizer": vec}, model_out)
    logger.info("Saved model to %s", model_out)


def main(argv: List[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Train baseline ranker")
    parser.add_argument("dataset", help="Path to train.jsonl")
    parser.add_argument("--out", default="model.pkl")
    args = parser.parse_args(argv)
    train_model(args.dataset, args.out)


if __name__ == "__main__":
    main()
