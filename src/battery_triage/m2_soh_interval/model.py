"""M2: SOH interval prediction from one pulse measurement.

Spec: docs/01_module_spec.md M2. Decisions: #9 (SOC modes), #27 (CIs), #28 (external validation).
- Models: mean baseline, ridge, LightGBM point, LightGBM quantile + CQR (conformalized quantile regression).
- Leakage control: outer GroupKFold over batteries (physical cells for NMC 2.1Ah); hyperparameters and
  conformal calibration use only the training groups of each outer fold (nested).
- Every model is trained on all SOC rows of the training batteries with SOC as a feature;
  SOC modes only change which row of a test battery is "the one measurement".
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import lightgbm as lgb
from scipy.stats import beta
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

U_COLS = [f"U{i}" for i in range(1, 22)]
FEATS = U_COLS + ["SOC"]
QUANTS = [0.05, 0.25, 0.5, 0.75, 0.95]
LOW_SOC = 20  # SOC band split for Mondrian conformal calibration (F14: storage SOC <= 20%)
# Small grid (small data: 52-98 batteries). Chosen inside each outer fold by inner group CV.
GRID = [dict(num_leaves=4, n_estimators=300), dict(num_leaves=8, n_estimators=300),
        dict(num_leaves=8, n_estimators=600), dict(num_leaves=16, n_estimators=300)]
BASE = dict(learning_rate=0.05, min_child_samples=10, subsample=0.8, subsample_freq=1,
            colsample_bytree=0.8, verbose=-1)


def _lgb(params, objective="regression", alpha=None, seed=0):
    p = dict(BASE, **params, objective=objective, random_state=seed)
    if alpha is not None:
        p["alpha"] = alpha
    return lgb.LGBMRegressor(**p)


def _select_params(X, y, g, seed):
    """Inner GroupKFold(3) on training groups -> grid point with lowest MAE."""
    k = min(3, len(np.unique(g)))
    best, best_mae = GRID[0], np.inf
    for params in GRID:
        err = []
        for tr, va in GroupKFold(k).split(X, y, g):
            m = _lgb(params, seed=seed).fit(X[tr], y[tr])
            err.append(np.abs(m.predict(X[va]) - y[va]).mean())
        if np.mean(err) < best_mae:
            best, best_mae = params, np.mean(err)
    return best


def fit_predict_fold(train: pd.DataFrame, test: pd.DataFrame, alpha: float = 0.10, seed: int = 42) -> pd.DataFrame:
    """Train all models on `train` rows, predict every row of `test`. Returns test rows + predictions."""
    X, y, g = train[FEATS].to_numpy(), train.SOH.to_numpy(), train.group_id.to_numpy()
    Xt = test[FEATS].to_numpy()
    out = test[["dataset", "battery_id", "group_id", "SOC", "SOH"]].copy()

    out["pred_mean"] = y.mean()
    ridge = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-3, 3, 13))).fit(X, y)
    out["pred_ridge"] = ridge.predict(Xt)

    params = _select_params(X, y, g, seed)
    out["pred_lgb"] = _lgb(params, seed=seed).fit(X, y).predict(Xt)

    # CQR: proper-train / calibration split by groups (75/25)
    tr_idx, cal_idx = next(GroupShuffleSplit(1, test_size=0.25, random_state=seed).split(X, y, g))
    qm = {q: _lgb(params, "quantile", q, seed).fit(X[tr_idx], y[tr_idx]) for q in QUANTS}
    lo_c, hi_c = qm[0.05].predict(X[cal_idx]), qm[0.95].predict(X[cal_idx])
    scores = np.maximum(lo_c - y[cal_idx], y[cal_idx] - hi_c)
    # Mondrian CQR: separate conformal quantile per SOC band (low <= 20% vs high), because
    # pulse signal is weaker at low SOC (fig1-02) and stored batteries sit at <= 20% SOC (F14).
    cal_band = train.SOC.to_numpy()[cal_idx] <= LOW_SOC
    test_band = test.SOC.to_numpy() <= LOW_SOC

    def _qhat(s):
        n = len(s)
        level = min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)
        return np.quantile(s, level, method="higher")

    qhat_band = {True: _qhat(scores[cal_band]), False: _qhat(scores[~cal_band])}
    qhat = np.where(test_band, qhat_band[True], qhat_band[False])
    raw = np.column_stack([qm[q].predict(Xt) for q in QUANTS])
    raw.sort(axis=1)                                   # no quantile crossing
    raw[:, 0] -= qhat
    raw[:, -1] += qhat
    raw[:, 1] = np.minimum(raw[:, 1], raw[:, 2]); raw[:, 3] = np.maximum(raw[:, 3], raw[:, 2])
    raw[:, 0] = np.minimum(raw[:, 0], raw[:, 1]); raw[:, 4] = np.maximum(raw[:, 4], raw[:, 3])
    for j, q in enumerate(QUANTS):
        out[f"q{int(q * 100):02d}"] = raw[:, j]
    out["qhat"] = qhat
    out["params"] = str(params)
    return out


def crossval_dataset(df: pd.DataFrame, n_splits: int = 5, seed: int = 42) -> pd.DataFrame:
    """Within-dataset outer GroupKFold. Returns out-of-fold predictions for all rows."""
    parts = []
    groups = df.group_id.to_numpy()
    k = min(n_splits, len(np.unique(groups)))
    for fold, (tr, te) in enumerate(GroupKFold(k).split(df, groups=groups)):
        tr_df, te_df = df.iloc[tr], df.iloc[te]
        assert not set(tr_df.group_id) & set(te_df.group_id)   # leakage guard
        p = fit_predict_fold(tr_df, te_df, seed=seed + fold)
        p["fold"] = fold
        parts.append(p)
    return pd.concat(parts, ignore_index=True)


def pick_measurement(pred: pd.DataFrame, mode: str, seed: int = 42) -> pd.DataFrame:
    """One measurement per battery: random_one (any SOC), fixed_50, low_soc (SOC <= 20)."""
    if mode == "fixed_50":
        sel = pred[pred.SOC == 50]
    elif mode in ("random_one", "low_soc"):
        pool = pred if mode == "random_one" else pred[pred.SOC <= 20]
        sel = pool.groupby("battery_id", group_keys=False).sample(1, random_state=seed)
    else:
        raise ValueError(mode)
    return sel.reset_index(drop=True)


# ---------- statistics (decision #27) ----------
def clopper_pearson(k: int, n: int, a: float = 0.05) -> tuple[float, float]:
    lo = beta.ppf(a / 2, k, n - k + 1) if k > 0 else 0.0
    hi = beta.ppf(1 - a / 2, k + 1, n - k) if k < n else 1.0
    return float(lo), float(hi)


def group_bootstrap_ci(values: np.ndarray, groups: np.ndarray, B: int = 2000, seed: int = 0):
    """95% CI of the mean, resampling groups (batteries / physical cells)."""
    rng = np.random.default_rng(seed)
    ug = np.unique(groups)
    sums = pd.Series(values).groupby(groups).sum().reindex(ug).to_numpy()
    cnts = pd.Series(values).groupby(groups).size().reindex(ug).to_numpy()
    idx = rng.integers(0, len(ug), size=(B, len(ug)))
    means = sums[idx].sum(1) / cnts[idx].sum(1)
    return float(np.mean(values)), float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def summarize(sel: pd.DataFrame, thresholds=(0.60, 0.85)) -> dict:
    """Metrics for one dataset x SOC mode (one measurement per battery)."""
    n_bat = sel.battery_id.nunique()
    n_grp = sel.group_id.nunique()
    r = {"n_batteries": n_bat, "n_groups": n_grp}
    for m in ["mean", "ridge", "lgb"]:
        mae, lo, hi = group_bootstrap_ci(np.abs(sel[f"pred_{m}"] - sel.SOH).to_numpy(), sel.group_id.to_numpy())
        r[f"mae_{m}"], r[f"mae_{m}_lo"], r[f"mae_{m}_hi"] = mae, lo, hi
    mae, lo, hi = group_bootstrap_ci(np.abs(sel.q50 - sel.SOH).to_numpy(), sel.group_id.to_numpy())
    r["mae_q50"], r["mae_q50_lo"], r["mae_q50_hi"] = mae, lo, hi
    cov = ((sel.SOH >= sel.q05) & (sel.SOH <= sel.q95)).to_numpy()
    # CP over independent units: groups (physical cells) when batteries share a group
    k_unit = pd.Series(cov).groupby(sel.group_id.to_numpy()).mean().round().sum() if n_grp < n_bat else cov.sum()
    n_unit = n_grp
    r["coverage"] = cov.mean()
    r["coverage_lo"], r["coverage_hi"] = clopper_pearson(int(k_unit), int(n_unit))
    w, wlo, whi = group_bootstrap_ci((sel.q95 - sel.q05).to_numpy(), sel.group_id.to_numpy())
    r["width"], r["width_lo"], r["width_hi"] = w, wlo, whi
    for th in thresholds:
        s = ((sel.q05 < th) & (sel.q95 > th)).to_numpy()
        k = pd.Series(s).groupby(sel.group_id.to_numpy()).mean().round().sum() if n_grp < n_bat else s.sum()
        r[f"straddle_{th:.2f}"] = s.mean()
        r[f"straddle_{th:.2f}_lo"], r[f"straddle_{th:.2f}_hi"] = clopper_pearson(int(k), int(n_unit))
        flip = ((sel.q50 >= th) != (sel.SOH >= th)).to_numpy()
        r[f"flip_{th:.2f}"] = flip.mean()
    return r
