"""
Error matrix of estimated area proportions, accuracy metrics and area estimates with standard errors,
following Olofsson et al. (2014), "Good practices for estimating area and assessing accuracy of land
change", Remote Sensing of Environment 148, 42-57. Equation numbers below refer to that paper.

Notation (one unit: a tile or a region-year)
  i = map class (row, stratum), j = reference class (column), k = the class a metric is about
  n_ij      sample counts (here: pixels) in cell (i, j);  n_i. = sum_j n_ij
  u_ij      = n_ij / n_i.        share of cell (i, j) within stratum i
  A_m,i     mapped area of class i;  A = sum_i A_m,i;  W_i = A_m,i / A  (stratum weight)

Two ways to get standard errors:
  stratified_estimates   pixels as a stratified random sample (strata = map classes), Olofsson eqs. 4-11.
  cluster_estimates      tiles as the sampling units: every metric is a ratio of tile area totals
                         sum_t y_t / sum_t x_t, with the linearized ("with replacement") ratio variance.

A stratum with n_i. <= 1 has no variance estimate: it adds 0 to the sums below, and the UA of that class
gets NaN. All functions are pure (numpy / pandas, no I/O).
"""
import numpy as np
import pandas as pd

Z95 = 1.959963984540054  # 95% quantile of the standard normal distribution (CI = +- Z95 * SE)
CLASS_METRICS = ['UA', 'PA', 'F1', 'p_map', 'p_ref', 'Area_map_ha', 'Area_est_ha'] # metrics for each class, in the order they appear in the output DataFrame


def _square(counts):
    """Square float matrix with the union of the row and column labels, in first-seen order."""
    counts = pd.DataFrame(counts)
    labels = list(dict.fromkeys(list(counts.index) + list(counts.columns))) # unique labels in first-seen order
    return counts.reindex(index=labels, columns=labels, fill_value=0).fillna(0).astype(float), labels


def _div(a, b):
    """a / b, with 0 where b == 0 (a plain float for scalars, so result tables get numeric columns)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    out = np.divide(a, b, out=np.zeros(np.broadcast(a, b).shape), where=b != 0)
    return float(out) if out.ndim == 0 else out


# ============================================================ stratified sample (Olofsson et al. 2014) ====

def binomial_term(u, n_i):
    """u (1 - u) / (n_i. - 1): the variance of a share u estimated from the n_i. units of one stratum.
    0 for a stratum with n_i. <= 1 (no variance estimate)."""
    return _div(u * (1 - u), np.where(n_i > 1, n_i - 1, 0))


def area_proportions(n, W):
    """Eq. 4: p_ij = W_i * n_ij / n_i.  (error matrix of estimated area proportions)."""
    u = _div(n, n.sum(axis=1)[:, None])
    return W[:, None] * u


def var_cell(n, W):
    """Variance of every p_ij: only stratum i contributes, V(p_ij) = W_i^2 u_ij (1 - u_ij) / (n_i. - 1)."""
    n_i = n.sum(axis=1)
    u = _div(n, n_i[:, None])
    return W[:, None] ** 2 * binomial_term(u, n_i[:, None])


def overall_accuracy(n, W):
    """Eq. 1 and eq. 5:  O = sum_k p_kk,   V(O) = sum_i W_i^2 U_i (1 - U_i) / (n_i. - 1)."""
    n_i = n.sum(axis=1)
    U = _div(np.diag(n), n_i)
    oa = np.trace(area_proportions(n, W))
    var = (W ** 2 * binomial_term(U, n_i)).sum()
    return oa, var


def users_accuracy(n, k):
    """Eq. 2 and eq. 6:  U_k = p_kk / p_k. = n_kk / n_k.,   V(U_k) = U_k (1 - U_k) / (n_k. - 1).
    NaN variance when n_k. <= 1."""
    n_k = n[k].sum()
    U = _div(n[k, k], n_k)
    var = U * (1 - U) / (n_k - 1) if n_k > 1 else np.nan
    return U, var


def reference_proportion(n, W, k):
    """Eq. 9 and eq. 10:  p_.k = sum_i W_i n_ik / n_i.,   V(p_.k) = sum_i W_i^2 u_ik (1 - u_ik) / (n_i. - 1).
    The estimated (sample-based) area of class k is A * p_.k (eq. 11), with SE = A * SE(p_.k)."""
    n_i = n.sum(axis=1)
    u_k = _div(n[:, k], n_i)
    p = (W * u_k).sum()
    var = (W ** 2 * binomial_term(u_k, n_i)).sum()
    return p, var


def producers_accuracy(n, W, k):
    """
    Eq. 3 and eq. 7:  P_k = p_kk / p_.k
      V(P_k) = 1 / p_.k^2 * [ W_k^2 (1 - P_k)^2 U_k (1 - U_k) / (n_k. - 1)
                              + P_k^2 * sum_{i != k} W_i^2 u_ik (1 - u_ik) / (n_i. - 1) ]
    (eq. 7 is written with the mapped areas N_i. instead of W_i; N_i. = A * W_i and N_.k = A * p_.k, so A cancels.)
    """
    n_i = n.sum(axis=1)
    u_k = _div(n[:, k], n_i)
    p_ref, _ = reference_proportion(n, W, k)
    if p_ref == 0:  # class absent from the reference: PA not defined
        return np.nan, np.nan
    p_kk = W[k] * u_k[k]
    P = _div(p_kk, p_ref)
    U = u_k[k]
    others = np.arange(len(W)) != k
    inner = (W[k] ** 2 * (1 - P) ** 2 * binomial_term(U, n_i[k])
             + P ** 2 * (W[others] ** 2 * binomial_term(u_k[others], n_i[others])).sum())
    return P, _div(inner, p_ref ** 2)


def f1_score(n, W, k):
    """
    F1_k = 2 p_kk / (p_k. + p_.k)  (= 2 U_k P_k / (U_k + P_k)).
    Variance by the same linearization as eq. 7 (F1 has no formula in the paper):
      V(F1_k) = 1 / (p_k. + p_.k)^2 * [ W_k^2 (2 - F1_k)^2 U_k (1 - U_k) / (n_k. - 1)
                                        + F1_k^2 * sum_{i != k} W_i^2 u_ik (1 - u_ik) / (n_i. - 1) ]
    Derivation: a pixel of stratum k counts 2 - F1 if it is correct and -F1 if not; a pixel of another stratum
    i counts -F1 if its reference class is k, else 0. Each stratum then adds W_i^2 * (variance of these values) / n_i..
    """
    n_i = n.sum(axis=1)
    u_k = _div(n[:, k], n_i)
    p_ref, _ = reference_proportion(n, W, k)
    p_kk = W[k] * u_k[k]
    denom = W[k] + p_ref
    if denom == 0:  # class absent from both maps: F1 not defined
        return np.nan, np.nan
    F = _div(2 * p_kk, denom)
    U = u_k[k]
    others = np.arange(len(W)) != k
    inner = (W[k] ** 2 * (2 - F) ** 2 * binomial_term(U, n_i[k])
             + F ** 2 * (W[others] ** 2 * binomial_term(u_k[others], n_i[others])).sum())
    return F, _div(inner, denom ** 2)


def stratified_estimates(counts, map_area):
    """
    All Olofsson et al. (2014) estimates of one unit, pixels treated as a stratified random sample.

    counts:   sample counts n_ij, rows = map class (stratum), columns = reference class (DataFrame).
    map_area: mapped area A_m,i of every map class (Series indexed by class, e.g. ha); W_i = A_m,i / A.
              With a census (every pixel compared) it is the pixel count times the pixel area.

    Returns dict with
      'cells':   Map_Class, Reference_Class, Pixels, p_ij, p_ij_SE
      'classes': Class, UA, PA, F1, p_map, p_ref, Area_map, Area_est, each with <metric>_SE
      'overall': OA, OA_SE, Area, N (sample units)
    """
    counts, labels = _square(counts)  # original counts matrix, square with all classes in first-seen order
    n = counts.to_numpy()
    A_m = pd.Series(map_area, dtype=float).reindex(labels).fillna(0).to_numpy()
    A = A_m.sum()
    W = A_m / A # stratum weights (mapped area proportions)

    # error matrix of area proportions (eq. 4)
    p, v = area_proportions(n, W), var_cell(n, W)
    cells = pd.DataFrame([{'Map_Class': ci, 'Reference_Class': cj, 'Pixels': n[i, j],
                           'p_ij': p[i, j], 'p_ij_SE': np.sqrt(v[i, j])}
                          for i, ci in enumerate(labels) for j, cj in enumerate(labels)])

    rows = []
    for k, cls in enumerate(labels): # metrics for every class
        ua, v_ua = users_accuracy(n, k)
        pa, v_pa = producers_accuracy(n, W, k)
        f1, v_f1 = f1_score(n, W, k)
        p_ref, v_ref = reference_proportion(n, W, k)
        rows.append({'Class': cls,
                     'UA': ua, 'UA_SE': np.sqrt(v_ua),
                     'PA': pa, 'PA_SE': np.sqrt(v_pa),
                     'F1': f1, 'F1_SE': np.sqrt(v_f1),
                     # the mapped area is known (it defines the strata), so it has no sampling error
                     'p_map': W[k], 'p_map_SE': 0.0,
                     'p_ref': p_ref, 'p_ref_SE': np.sqrt(v_ref),
                     'Area_map': A_m[k], 'Area_map_SE': 0.0,
                     'Area_est': A * p_ref, 'Area_est_SE': A * np.sqrt(v_ref)})  # eq. 11

    oa, v_oa = overall_accuracy(n, W)
    return {'cells': cells, 'classes': pd.DataFrame(rows),
            'overall': {'OA': oa, 'OA_SE': np.sqrt(v_oa), 'Area': A, 'N': n.sum()}}


# ================================================================= cluster sample (tiles as units) ====

def ratio_var_cluster(y_t, x_t):
    """
    R = sum_t y_t / sum_t x_t over the clusters t = 1..T and its linearized variance (with replacement,
    no finite-population correction):
      V(R) = T / (T - 1) * sum_t (y_t - R x_t)^2 / (sum_t x_t)^2
    Returns (R, V(R)); V is NaN with fewer than 2 clusters.
    """
    y_t, x_t = np.asarray(y_t, dtype=float), np.asarray(x_t, dtype=float)
    x_sum = x_t.sum()
    if x_sum == 0:
        return np.nan, np.nan
    r = y_t.sum() / x_sum
    T = len(y_t)
    if T < 2:
        return r, np.nan
    return r, T / (T - 1) * ((y_t - r * x_t) ** 2).sum() / x_sum ** 2


def cluster_estimates(cluster_areas):
    """
    Estimates when whole clusters (tiles) are the sampling units and every pixel of a cluster is observed.

    cluster_areas: list of DataFrames, one per tile: area (e.g. ha) of every cell, rows = map class,
                   columns = reference class.
    Every metric is a ratio of tile totals (a_t,ij = area of cell (i, j) in tile t, A_t = tile area):
      p_ij  = sum_t a_t,ij       / sum_t A_t
      OA    = sum_t sum_k a_t,kk / sum_t A_t
      UA_k  = sum_t a_t,kk       / sum_t a_t,k.        (agreed area / mapped area of k)
      PA_k  = sum_t a_t,kk       / sum_t a_t,.k        (agreed area / reference area of k)
      F1_k  = sum_t 2 a_t,kk     / sum_t (a_t,k. + a_t,.k)
      p_map = sum_t a_t,k.       / sum_t A_t,    p_ref = sum_t a_t,.k / sum_t A_t
    The mapped share is estimated from the tiles too, so p_map and Area_map have an SE here.
    Returns the same dict as stratified_estimates, with 'overall' N = number of tiles.
    """
    labels = []
    for c in cluster_areas:
        labels += list(c.index) + list(c.columns)
    labels = list(dict.fromkeys(labels))
    a = np.stack([pd.DataFrame(c).reindex(index=labels, columns=labels, fill_value=0).fillna(0)
                  .to_numpy(dtype=float) for c in cluster_areas])  # a[t, i, j]
    A_t = a.sum(axis=(1, 2))                         # area of every tile
    mapped = a.sum(axis=2)                           # a_t,k.  (T x q)
    reference = a.sum(axis=1)                        # a_t,.k  (T x q)
    agreed = np.diagonal(a, axis1=1, axis2=2)        # a_t,kk  (T x q)
    A = A_t.sum()

    cells = []
    for i, ci in enumerate(labels):
        for j, cj in enumerate(labels):
            p, v = ratio_var_cluster(a[:, i, j], A_t)
            cells.append({'Map_Class': ci, 'Reference_Class': cj, 'Area': a[:, i, j].sum(),
                          'p_ij': p, 'p_ij_SE': np.sqrt(v)})

    rows = []
    for k, cls in enumerate(labels):
        rec = {'Class': cls}
        for metric, (y_t, x_t) in {
            'UA': (agreed[:, k], mapped[:, k]),
            'PA': (agreed[:, k], reference[:, k]),
            'F1': (2 * agreed[:, k], mapped[:, k] + reference[:, k]),
            'p_map': (mapped[:, k], A_t),
            'p_ref': (reference[:, k], A_t),
        }.items():
            r, v = ratio_var_cluster(y_t, x_t)
            rec[metric], rec[f'{metric}_SE'] = r, np.sqrt(v)
        rec['Area_map'], rec['Area_map_SE'] = A * rec['p_map'], A * rec['p_map_SE']
        rec['Area_est'], rec['Area_est_SE'] = A * rec['p_ref'], A * rec['p_ref_SE']
        rows.append(rec)

    oa, v_oa = ratio_var_cluster(agreed.sum(axis=1), A_t)
    return {'cells': pd.DataFrame(cells), 'classes': pd.DataFrame(rows),
            'overall': {'OA': oa, 'OA_SE': np.sqrt(v_oa), 'Area': A, 'N': len(cluster_areas)}}
