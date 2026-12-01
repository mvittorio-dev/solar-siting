"""Multi-criteria (AHP / weighted overlay) and data-driven ML siting."""
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import roc_auc_score

_RI = {1: 0, 2: 0, 3: .58, 4: .90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}


def ahp_weights(pairwise):
    """Saaty's AHP: principal-eigenvector weights and consistency ratio (CR < 0.1 is acceptable)."""
    A = np.asarray(pairwise, float)
    n = A.shape[0]
    vals, vecs = np.linalg.eig(A)
    k = np.argmax(vals.real)
    w = np.abs(vecs[:, k].real); w /= w.sum()
    ci = (vals[k].real - n) / (n - 1) if n > 2 else 0.0
    cr = ci / _RI[n] if _RI.get(n) else 0.0
    return w, float(cr)


def _scale(x, direction):
    x = np.asarray(x, float)
    lo, hi = np.nanpercentile(x, 2), np.nanpercentile(x, 98)
    s = np.clip((x - lo) / (hi - lo + 1e-12), 0, 1)
    return s if direction > 0 else 1 - s


def weighted_overlay(layers, weights, directions, constraints=None):
    """Weighted linear combination of min-max scaled criteria in [0, 1].

    ``directions``: +1 if larger is better (irradiation), -1 if smaller is better
    (distance to grid, slope). ``constraints``: boolean exclusion masks (True = excluded,
    e.g. protected areas, water, slope > 10°).
    """
    score = sum(w * _scale(l, d) for l, w, d in zip(layers, weights, directions))
    for c in constraints or []:
        score = np.where(c, np.nan, score)
    return score


def fit_siting_model(features, labels, names=None, random_state=0):
    """Learn revealed siting preferences from existing installations (presence vs.
    background) with gradient boosting. Returns (model, auc, importances dict)."""
    X = np.asarray(features); y = np.asarray(labels)
    rng = np.random.default_rng(random_state)
    test = rng.random(len(y)) < 0.3
    model = HistGradientBoostingClassifier(max_iter=200, random_state=random_state)
    model.fit(X[~test], y[~test])
    auc = roc_auc_score(y[test], model.predict_proba(X[test])[:, 1])
    imp = permutation_importance(model, X[test], y[test], scoring="roc_auc",
                                 n_repeats=5, random_state=random_state)
    names = names or [f"x{i}" for i in range(X.shape[1])]
    return model, float(auc), dict(zip(names, imp.importances_mean))
