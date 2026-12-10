"""Domain plug-in: a store's reorder advisor (the case study of the paper).

Fills the adapter contract:
  decision     evening order quantity (newsvendor order-up-to level from a 7-day moving average)
  cost         stock-out cost c_s per unit short + holding cost c_h per unit on hand, per day
  phases       quiet (days 0-79), rush (80-104), post-rush (105-119)
  data path    the advisor's state record, persisted after every sale; a storage fault replaces
               the stored state by a crash outcome (updates lost, or nothing usable)

`simulate` returns the cost of every episode (season). Called with fault=None it is the
fault-free twin; the same seed gives the same demand, so faulted and clean runs are paired.
"""
import numpy as np
from scipy.stats import norm

T = 120
PH = np.zeros(T, dtype=int); PH[80:105] = 1; PH[105:] = 2
PHASES = ['quiet', 'rush', 'post-rush']
PHASE_LENGTHS = [80, 25, 15]
LAM = np.array([20.0, 45.0, 12.0])
EV_PER_DAY = 30          # sale events per day in the crash experiment
COUNT_EVERY = 14         # physical count corrects the stock record


class Domain:
    name = 'retail'
    phases = PHASES
    phase_lengths = PHASE_LENGTHS

    def __init__(self, episodes=3000, seed=2026, fault_rate=0.03, stockout=10.0, holding=1.0, **_):
        self.N, self.seed, self.lam, self.cs, self.ch = episodes, seed, fault_rate, stockout, holding

    def events_per_season(self):
        return int(round(float(np.dot(LAM, PHASE_LENGTHS))))

    def simulate(self, fault=None, lam=None, cs=None, onset=None):
        """fault: object with arrays .total (bool) and .lost (float), one entry per measured crash.
        lam, cs override the fault rate and stock-out cost (for sweeps); onset confines faults to a phase."""
        rd = np.random.default_rng(self.seed)
        D = rd.poisson(LAM[PH], (self.N, T)).astype(float)
        P = np.broadcast_to(PH, (self.N, T))
        base = np.full(self.N, LAM[0])
        return simulate_core(D, P, base, np.full(self.N, 30.0), self.seed, fault,
                             self.lam if lam is None else lam, self.cs if cs is None else cs, self.ch, onset)

    def exposure(self, phase):
        return int((PH == phase).sum())


def simulate_core(D, P, base, stock0, seed, fault, lam, cs, ch, onset=None):
    """The reorder advisor over N episodes of T days.
    D: realised demand (N x T); P: phase of each day (N x T); base: configured mean demand per episode,
    used to start the forecast and to restart after a total loss; stock0: initial stock per episode."""
    N, T_ = D.shape
    rf = np.random.default_rng(seed + 7)
    U = rf.random((N, T_)); PICK = rf.integers(0, 10 ** 9, (N, T_))
    z = norm.ppf(cs / (cs + ch))
    I = stock0.astype(float).copy(); recI = I.copy()
    hist = np.repeat(base[:, None], 7, axis=1).astype(float)
    q_prev = np.zeros(N); cost = np.zeros(N)
    for t in range(T_):
        I += q_prev; recI += q_prev
        sales = np.minimum(I, D[:, t]); short = D[:, t] - sales; I -= sales
        recI -= sales
        hist = np.roll(hist, -1, axis=1); hist[:, -1] = sales
        if fault is not None:
            cr = (U[:, t] < lam) & (True if onset is None else (P[:, t] == onset))
            if cr.any():
                idx = PICK[:, t] % len(fault.total)
                total = cr & fault.total[idx]
                part = cr & ~fault.total[idx]
                L = fault.lost[idx]
                frac_today = np.minimum(L, EV_PER_DAY) / EV_PER_DAY
                miss = np.where(part, frac_today * hist[:, -1], 0.0)
                recI += miss; hist[:, -1] -= miss
                extra = np.where(part, np.maximum(L - EV_PER_DAY, 0) / EV_PER_DAY, 0.0)
                for k in range(1, 4):
                    f = np.clip(extra - (k - 1), 0, 1)
                    m = f * hist[:, -1 - k]
                    recI += m; hist[:, -1 - k] -= m
                recI = np.where(total, stock0, recI)
                hist = np.where(total[:, None], base[:, None], hist)
        if (t + 1) % COUNT_EVERY == 0:
            recI = I.copy()
        f = hist.mean(axis=1)
        S = f + z * np.sqrt(np.maximum(f, 1.0))
        q = np.maximum(0.0, S - recI)
        cost += cs * short + ch * I
        q_prev = q
    return cost
