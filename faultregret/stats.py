"""Statistics used by FaultRegret: bias-corrected and accelerated (BCa) bootstrap intervals and tie-aware rank
agreement. Only numpy is required."""
import math

import numpy as np

_SQRT2 = math.sqrt(2.0)


def _ndtr(x):
    return 0.5 * (1.0 + math.erf(x / _SQRT2))


def _ndtri(p):
    """Inverse standard normal CDF (Acklam's rational approximation, |error| < 1.2e-9)."""
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    lo = 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - lo:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def bca(replicates, estimate, jackknife, alpha=0.05):
    """BCa interval from bootstrap replicates of a statistic, its point estimate and its jackknife values."""
    reps = np.asarray(replicates, float)
    reps = reps[np.isfinite(reps)]
    if reps.size == 0:
        return (float('nan'), float('nan'))
    if np.all(reps == reps[0]):
        return (float(reps[0]), float(reps[0]))
    prop = (np.sum(reps < estimate) + 0.5 * np.sum(reps == estimate)) / reps.size
    z0 = _ndtri(min(max(prop, 1e-12), 1 - 1e-12))
    jk = np.asarray(jackknife, float)
    d = jk.mean() - jk
    den = 6.0 * (np.sum(d ** 2) ** 1.5)
    acc = float(np.sum(d ** 3) / den) if den > 0 else 0.0
    out = []
    for q in (alpha / 2, 1 - alpha / 2):
        z = _ndtri(q)
        adj = _ndtr(z0 + (z0 + z) / (1 - acc * (z0 + z)))
        out.append(float(np.quantile(reps, min(max(adj, 0.0), 1.0))))
    return tuple(out)


def mean_ci(x, boot=2000, seed=0, alpha=0.05):
    """Mean of per-scenario values with a BCa bootstrap interval over scenarios."""
    x = np.asarray(x, float)
    n = x.size
    est = float(x.mean())
    if n < 2:
        return est, (est, est)
    rng = np.random.default_rng(seed)
    reps = x[rng.integers(0, n, (boot, n))].mean(axis=1)
    jk = (x.sum() - x) / (n - 1)
    return est, bca(reps, est, jk, alpha)


def kendall_tau_b(a, b):
    """Kendall's tau-b (accounts for ties in both rankings). Returns nan if either ranking is constant."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = len(a)
    conc = disc = ta = tb = 0
    for i in range(n):
        for j in range(i + 1, n):
            da, db = np.sign(a[i] - a[j]), np.sign(b[i] - b[j])
            if da == 0 and db == 0:
                continue
            if da == 0:
                ta += 1
            elif db == 0:
                tb += 1
            elif da == db:
                conc += 1
            else:
                disc += 1
    den = math.sqrt((conc + disc + ta) * (conc + disc + tb))
    return (conc - disc) / den if den > 0 else float('nan')


def tie_share(x, resolution):
    """Share of pairs that are tied after rounding to `resolution`: high values make rank statistics uninformative."""
    r = np.round(np.asarray(x, float) / resolution)
    n = len(r)
    pairs = n * (n - 1) / 2
    tied = sum(1 for i in range(n) for j in range(i + 1, n) if r[i] == r[j])
    return tied / pairs if pairs else 0.0
