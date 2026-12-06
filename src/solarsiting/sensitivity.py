"""How much does a shortlist depend on the AHP weights?

AHP weights come from pairwise judgements ("grid distance is moderately more important
than slope"). Two analysts can reasonably differ by a step on Saaty's 1-9 scale. This
module perturbs every judgement by up to ``steps`` positions on that scale, keeps the
matrices that stay acceptably consistent, recomputes the weights, re-ranks the candidate
units each time and reports how often each unit stays on the shortlist.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import ndimage

from .screening import select_shortlist
from .suitability import _scale, ahp_weights

SAATY = np.array([1 / 9, 1 / 8, 1 / 7, 1 / 6, 1 / 5, 1 / 4, 1 / 3, 1 / 2, 1, 2, 3, 4, 5, 6, 7, 8, 9])


def perturb_judgements(pairwise, n=500, steps=1, max_cr=0.1, seed=0, max_tries=None):
    """Weight vectors from randomly perturbed pairwise matrices.

    Each upper-triangle judgement moves by a random integer in [-steps, steps] positions
    on the Saaty scale (reciprocals mirrored). Matrices with consistency ratio above
    ``max_cr`` are discarded. Returns an (m, k) array of weights, m <= n.
    """
    A = np.asarray(pairwise, float)
    k = A.shape[0]
    rng = np.random.default_rng(seed)
    pos = np.abs(np.log(SAATY)[None, :] - np.log(A)[..., None]).argmin(-1)   # index on the scale
    iu = np.triu_indices(k, 1)
    out, tries = [], 0
    max_tries = max_tries or 20 * n
    while len(out) < n and tries < max_tries:
        tries += 1
        P = np.ones_like(A)
        idx = np.clip(pos[iu] + rng.integers(-steps, steps + 1, size=len(iu[0])), 0, len(SAATY) - 1)
        P[iu] = SAATY[idx]
        P[(iu[1], iu[0])] = 1 / SAATY[idx]
        w, cr = ahp_weights(P)
        if cr <= max_cr:
            out.append(w)
    return np.array(out)


def shortlist_stability(layers, directions, weight_samples, units, top_k=10, base_weights=None,
                         xy=None, min_sep=0.0):
    """Re-rank candidate units under each weight vector.

    ``layers``/``directions`` are the AHP criteria as in ``weighted_overlay``; ``units`` is
    an int label grid (0 = not a unit). A unit's score is the mean cell score inside it.
    With ``xy`` (unit centres) and ``min_sep``, the shortlist is chosen with the same spacing
    rule as ``screening.select_shortlist``. Returns (table, cell_frequency): table has one row
    per unit with its base-case shortlist position (0 = not shortlisted), the share of samples
    in which it is shortlisted, and the 5th/50th/95th percentile of its plain score rank;
    cell_frequency maps the share back onto the grid.
    """
    scaled = [_scale(l, d) for l, d in zip(layers, directions)]
    ids = np.arange(1, int(units.max()) + 1)
    unit_means = np.stack([ndimage.mean(np.nan_to_num(s), units, ids) for s in scaled], axis=1)  # (U, k)

    def ranks(w):
        score = unit_means @ np.asarray(w)
        order = np.argsort(-score)
        r = np.empty_like(order); r[order] = np.arange(1, len(order) + 1)
        return r

    def picked(w):
        sel = np.zeros(len(ids), int)
        idx = select_shortlist(unit_means @ np.asarray(w), xy, top_k, min_sep)
        sel[idx] = np.arange(1, len(idx) + 1)
        return sel

    R = np.stack([ranks(w) for w in weight_samples])          # (m, U)
    picks = np.stack([picked(w) > 0 for w in weight_samples])
    table = pd.DataFrame({"unit_id": ids,
                          "share_in_top": picks.mean(0),
                          "rank_p05": np.percentile(R, 5, axis=0),
                          "rank_p50": np.median(R, axis=0),
                          "rank_p95": np.percentile(R, 95, axis=0)})
    if base_weights is not None:
        table.insert(1, "base_shortlist_pos", picked(base_weights))
    lut = np.concatenate([[np.nan], table.share_in_top.to_numpy()])
    freq = lut[units]
    return table, freq
