"""Companion measures of FaultRegret. Every function is domain-independent: it takes per-episode
regret arrays or per-design summaries, never anything specific to a system."""
import numpy as np
from scipy.stats import kendalltau


def regret(faulted, clean):
    """Per-episode fault-induced regret on paired (common-random-number) episodes."""
    faulted, clean = np.asarray(faulted, float), np.asarray(clean, float)
    assert faulted.shape == clean.shape, 'faulted and clean runs must be paired episode by episode'
    return faulted - clean


def boot_ci(x, B=2000, seed=7, level=0.95):
    """Bootstrap confidence interval for the mean (P6)."""
    x = np.asarray(x, float)
    r = np.random.default_rng(seed)
    m = x[r.integers(0, len(x), (B, len(x)))].mean(axis=1)
    a = (1 - level) / 2
    return [float(v) for v in np.percentile(m, [100 * a, 100 * (1 - a)])]


def cvar(x, alpha=0.05):
    """Mean of the worst alpha share of episodes (P2)."""
    x = np.sort(np.asarray(x, float))
    k = max(1, int(alpha * len(x)))
    return float(x[-k:].mean())


def psi(per_phase):
    """Phase-sensitivity index: (max - min) / mean of regret per exposed unit across phases (P2)."""
    p = np.asarray(per_phase, float)
    m = p.mean()
    return float((p.max() - p.min()) / m) if m else 0.0


def psi_weighted(per_phase, phase_lengths):
    """PSI with the mean weighted by phase length, as reported in the paper."""
    p, w = np.asarray(per_phase, float), np.asarray(phase_lengths, float)
    m = float(np.dot(p, w) / w.sum())
    return float((p.max() - p.min()) / m) if m else 0.0


def silent_share(regret_by_fault, silent_flags):
    """Share of total regret caused by faults that raise no error (P3)."""
    r = np.asarray(regret_by_fault, float)
    s = np.asarray(silent_flags, bool)
    tot = r.clip(min=0).sum()
    return float(r[s].clip(min=0).sum() / tot) if tot else 0.0


def rank_agreement(classical, regrets):
    """Kendall's tau between a classical 'badness' measure (higher = worse) and regret (P1).
    High tau: the classical measure is an adequate proxy here. Low tau: it misleads."""
    t = kendalltau(classical, regrets)[0]
    return float(t)


def rho(dR_without, dR_with, extra_overhead):
    """Regret removed per unit of extra overhead (P4)."""
    return float((dR_without - dR_with) / extra_overhead) if extra_overhead else float('inf')
