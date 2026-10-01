from __future__ import annotations
import numpy as np


def ridge_forecast(train: list[dict], predict: list[dict], alpha: float, feature_names=None) -> dict:
    X = np.array([r["features"] for r in train], dtype=float)
    y = np.array([r["target"] for r in train], dtype=float)
    if np.any(np.isnan(y)):
        raise ValueError("All training rows require target")
    P = np.array([r["features"] for r in predict], dtype=float)
    if X.ndim != 2 or P.ndim != 2 or X.shape[1] != P.shape[1]:
        raise ValueError("Feature dimensions must match")
    mean = X.mean(axis=0)
    std = X.std(axis=0)
    std[std == 0] = 1.0
    Xs = (X - mean) / std
    Ps = (P - mean) / std
    # Add intercept. Do not regularize intercept.
    A = np.c_[np.ones(len(Xs)), Xs]
    R = np.eye(A.shape[1]) * alpha
    R[0, 0] = 0.0
    beta = np.linalg.solve(A.T @ A + R, A.T @ y)
    yhat = A @ beta
    pred = np.c_[np.ones(len(Ps)), Ps] @ beta
    err = yhat - y
    rmse = float(np.sqrt(np.mean(err**2)))
    mae = float(np.mean(np.abs(err)))
    ss_res = float(np.sum(err**2))
    ss_tot = float(np.sum((y - y.mean())**2))
    r2 = None if ss_tot == 0 else float(1 - ss_res/ss_tot)
    names = feature_names or [f"x{i}" for i in range(X.shape[1])]
    return {
        "model": "ridge_regression_numpy",
        "alpha": alpha,
        "feature_names": names,
        "intercept": float(beta[0]),
        "standardized_coefficients": {n: float(v) for n, v in zip(names, beta[1:])},
        "train_metrics": {"rmse": rmse, "mae": mae, "r2": r2, "n": len(y)},
        "predictions": [float(v) for v in pred],
        "warning": "This statistical forecast is only as valid as the supplied historical and forecast features. It is not a substitute for a validated site-specific production model.",
    }
