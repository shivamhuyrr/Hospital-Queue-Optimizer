"""models/tree_model.py
Lightweight inference for XGBoost tree ensembles exported to JSON.

The production API runs on a serverless function with a tight bundle-size limit, so the
serving path should not pull in xgboost / scikit-learn / scipy. `train_models.py` exports the
trained boosters to plain JSON with this module, and `load_tree_model` evaluates them using
only NumPy. The sklearn-style API (`predict`, `predict_proba`, `feature_names_in_`) matches
what the rest of the codebase already expects.
"""
import json
import math

import numpy as np


def _export_node(node, features):
    if "leaf" in node:
        return float(node["leaf"])
    kids = {c["nodeid"]: _export_node(c, features) for c in node["children"]}
    yes, no = node["yes"], node["no"]
    missing = node.get("missing", no)
    if missing not in (yes, no):
        raise ValueError("XGBoost tree routes missing values to a third child")
    if node["split"] in features:
        idx = features.index(node["split"])
    else:
        idx = int(str(node["split"]).lstrip("f"))
    return [idx, float(node["split_condition"]), 1 if missing == yes else 0, kids[yes], kids[no]]


def export_trees(model, path, task):
    """Export a fitted XGBRegressor/XGBClassifier to a compact JSON file.

    task: "regression" (predict returns raw margins) or "binary" (predict_proba).
    """
    if task not in ("regression", "binary"):
        raise ValueError("task must be 'regression' or 'binary'")
    booster = model.get_booster()
    cfg = json.loads(booster.save_config())
    objective = cfg["learner"]["objective"]["name"]
    param = cfg["learner"]["learner_model_param"]
    base_score = float(str(param["base_score"]).strip("[]"))
    if task == "binary":
        if objective != "binary:logistic":
            raise ValueError(f"unsupported binary objective: {objective}")
        base_margin = math.log(base_score / (1.0 - base_score))
    else:
        base_margin = base_score
    features = list(getattr(model, "feature_names_in_", []))
    if not features:
        features = list(cfg["learner"]["feature_names"])
    trees = []
    for dump in booster.get_dump(dump_format="json"):
        trees.append(_export_node(json.loads(dump), features))
    spec = {
        "format": "xgb-trees-v1",
        "task": task,
        "objective": objective,
        "features": features,
        "base_margin": base_margin,
        "trees": trees,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(spec, fh, separators=(",", ":"))


def _compile(node):
    if isinstance(node, list):
        idx, threshold, missing_yes, yes, no = node
        return (int(idx), float(threshold), bool(missing_yes), _compile(yes), _compile(no))
    return float(node)


def _eval_tree(node, row):
    while isinstance(node, tuple):
        idx, threshold, missing_yes, yes, no = node
        value = row[idx]
        if value != value:  # NaN
            node = yes if missing_yes else no
        else:
            node = yes if value < threshold else no
    return node


class _BaseTreeModel:
    def __init__(self, spec):
        self.task = spec["task"]
        self.objective = spec.get("objective")
        self.feature_names_in_ = np.array(spec["features"], dtype=object)
        self.base_margin = float(spec["base_margin"])
        self.trees = tuple(_compile(tree) for tree in spec["trees"])

    def _as_matrix(self, X):
        if hasattr(X, "columns"):
            X = X[list(self.feature_names_in_)].to_numpy(dtype=float)
        else:
            X = np.asarray(X, dtype=float)
        if X.ndim == 1:
            X = X.reshape(1, -1)
        if X.shape[1] != len(self.feature_names_in_):
            raise ValueError(f"expected {len(self.feature_names_in_)} features, got {X.shape[1]}")
        return X

    def _raw_margins(self, X):
        X = self._as_matrix(X)
        out = np.empty(len(X), dtype=float)
        for i, row in enumerate(X):
            total = self.base_margin
            for tree in self.trees:
                total += _eval_tree(tree, row)
            out[i] = total
        return out


class TreeRegressor(_BaseTreeModel):
    def predict(self, X):
        return self._raw_margins(X)


class TreeClassifier(_BaseTreeModel):
    def predict_proba(self, X):
        margin = self._raw_margins(X)
        p = 1.0 / (1.0 + np.exp(-margin))
        return np.column_stack([1.0 - p, p])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


def load_tree_model(path):
    with open(path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    if spec.get("format") != "xgb-trees-v1":
        raise ValueError(f"Unsupported model format in {path}")
    if spec["task"] == "regression":
        return TreeRegressor(spec)
    if spec["task"] == "binary":
        return TreeClassifier(spec)
    raise ValueError(f"Unsupported task in {path}: {spec['task']}")
