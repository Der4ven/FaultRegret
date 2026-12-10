"""Domain plug-in: the reorder advisor driven by REAL demand (M5 Walmart daily unit sales).

Same decision, cost function and fault handling as `retail`; only the world changes. Each episode is a
real 120-day season of one item in one store (see scripts/prepare_m5.py). Phases come from the calendar:
weekday (Mon-Thu), weekend (Fri-Sun), event day. Faulted and fault-free runs replay the same real demand,
so the pairing is exact; randomness enters only through when crashes occur and which outcome is drawn.
"""
import numpy as np

from .retail import simulate_core

PHASES = ['weekday', 'weekend', 'event day']


class Domain:
    name = 'retail_m5'
    phases = PHASES

    def __init__(self, data, seed=2026, fault_rate=0.03, stockout=10.0, holding=1.0, episodes=None, **_):
        z = np.load(data)
        self.D, self.P, self.base = z['D'].astype(float), z['P'].astype(int), z['base'].astype(float)
        if episodes:
            self.D, self.P, self.base = self.D[:episodes], self.P[:episodes], self.base[:episodes]
        self.meta = {k: z[k][:len(self.D)] for k in ['item', 'store', 'cat', 'start']}
        self.N = len(self.D)
        self.seed, self.lam, self.cs, self.ch = seed, fault_rate, stockout, holding
        self.phase_lengths = [float((self.P == k).sum(axis=1).mean()) for k in range(len(PHASES))]

    def events_per_season(self):
        return int(round(float(self.D.sum(axis=1).mean())))

    def simulate(self, fault=None, lam=None, cs=None, onset=None):
        return simulate_core(self.D, self.P, self.base, 1.5 * self.base, self.seed, fault,
                             self.lam if lam is None else lam, self.cs if cs is None else cs, self.ch, onset)

    def exposure(self, phase):
        return self.phase_lengths[phase]
