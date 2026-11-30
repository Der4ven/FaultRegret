"""What a study returns: regret with intervals, the selection rule, a verdict, and a check of classical measures."""
from dataclasses import dataclass, field
from typing import Callable, Dict, Hashable, List, Optional

import numpy as np

from .stats import bca, kendall_tau_b, tie_share


@dataclass
class Result:
    name: str
    mechanisms: List[Hashable]
    models: List[str]
    twin: np.ndarray
    regret: Dict[tuple, np.ndarray]
    inner: List[Dict[tuple, np.ndarray]]
    overhead: Dict[Hashable, float]
    overhead_unit: str
    materiality: float
    boot: int = 2000
    seed: int = 0
    labels: Dict[Hashable, str] = field(default_factory=dict)
    measures: Dict[tuple, Dict[str, float]] = field(default_factory=dict)

    # ------------------------------------------------------------------ resampling machinery
    def __post_init__(self):
        self.cells = list(self.regret)
        n = len(self.twin)
        X = np.stack([self.regret[c] for c in self.cells])                        # cells x scenarios
        self._means = X.mean(axis=1)
        self._jack = (X.sum(axis=1, keepdims=True) - X) / max(n - 1, 1)           # cells x scenarios
        rng = np.random.default_rng([self.seed, 104729])
        reps = np.empty((self.boot, len(self.cells)))
        stacks = [X] + [np.stack([d[c] for c in self.cells]) for d in self.inner]
        for b in range(self.boot):
            idx = rng.integers(0, n, n)
            src = stacks[0] if not self.inner else stacks[1 + rng.integers(0, len(self.inner))]
            reps[b] = src[:, idx].mean(axis=1)
        self._reps = reps

    def _stat(self, f: Callable[[Dict[tuple, np.ndarray]], np.ndarray]):
        """Point estimate and BCa interval of any statistic f of the cell means (f must accept arrays)."""
        def on(mat):
            return np.asarray(f({c: mat[..., i] for i, c in enumerate(self.cells)}), float)
        est = float(on(self._means))
        return est, bca(on(self._reps), est, on(self._jack.T))

    def label(self, m):
        return self.labels.get(m, str(m))

    # ------------------------------------------------------------------ regret
    def mean(self, model, mechanism):
        return float(self.regret[(model, mechanism)].mean())

    def interval(self, model, mechanism):
        return self._stat(lambda d: d[(model, mechanism)])[1]

    def worst(self, mechanism, models=None):
        """Worst case over fault models (the robust view): (regret, model)."""
        ms = models or self.models
        vals = [(self.mean(fm, mechanism), fm) for fm in ms]
        return max(vals)

    def material(self, model, mechanism):
        return self.mean(model, mechanism) > self.materiality

    def table(self):
        rows = []
        for m in self.mechanisms:
            r = dict(mechanism=m, label=self.label(m), overhead=self.overhead.get(m))
            for fm in self.models:
                lo, hi = self.interval(fm, m)
                r[fm] = dict(regret=self.mean(fm, m), ci=(lo, hi), material=self.material(fm, m))
            r['worst'], r['worst_model'] = self.worst(m)
            rows.append(r)
        return rows

    # ------------------------------------------------------------------ selection rule J = regret + kappa * overhead
    def _dr(self, m, model):
        return self.mean(model, m) if model else self.worst(m)[0]

    def frontier(self, model: Optional[str] = None):
        """Mechanisms not dominated in (regret, overhead); regret is the worst case over models unless one is named."""
        if not self.overhead:
            raise ValueError('frontier needs overhead for every mechanism')
        items = [(m, self._dr(m, model), self.overhead[m]) for m in self.mechanisms]
        keep = [a for a in items if not any(b[1] <= a[1] and b[2] <= a[2] and (b[1] < a[1] or b[2] < a[2]) for b in items)]
        keep.sort(key=lambda a: (a[2], a[1]))
        return [dict(mechanism=m, regret=r, overhead=o) for m, r, o in keep]

    def break_even(self, model: Optional[str] = None):
        """Price of one unit of overhead at which each more protective frontier neighbour becomes worth it, with a
        BCa interval. A price whose interval includes zero is not distinguishable from 'never worth it'."""
        f = self.frontier(model)
        out = []
        for lo, hi in zip(f, f[1:]):
            dO = hi['overhead'] - lo['overhead']
            a, b = lo['mechanism'], hi['mechanism']
            if model:
                g = lambda d, a=a, b=b: (d[(model, a)] - d[(model, b)]) / dO
            else:
                g = lambda d, a=a, b=b: (np.max([d[(fm, a)] for fm in self.models], axis=0)
                                         - np.max([d[(fm, b)] for fm in self.models], axis=0)) / dO
            est, ci = self._stat(g)
            out.append(dict(cheaper=a, protective=b, price=est, ci=ci))
        return out

    def choose(self, kappa: float, model: Optional[str] = None):
        """The mechanism of least J = regret + kappa * overhead."""
        return min(self.mechanisms, key=lambda m: (self._dr(m, model) + kappa * self.overhead[m], self.overhead[m]))

    def verdict(self, kappa: Optional[float] = None, model: Optional[str] = None) -> str:
        """Plain-language decision: which mechanism, and whether the choice needs a price of overhead at all."""
        dr = {m: self._dr(m, model) for m in self.mechanisms}
        view = 'under %s' % model if model else 'in the worst case over %d fault model(s)' % len(self.models)
        safe = [m for m in self.mechanisms if dr[m] <= self.materiality]
        lines = []
        if not safe:
            best = min(self.mechanisms, key=lambda m: dr[m])
            return ('No mechanism keeps regret below the materiality threshold (%.4g) %s. The least regret is %s '
                    '(%.4g). Consider mechanisms outside this set, or the application-level controls that bound '
                    'how long a fault persists.' % (self.materiality, view, self.label(best), dr[best]))
        if not self.overhead:
            best = min(safe, key=lambda m: dr[m])
            return ('%d mechanism(s) keep regret immaterial %s; without overhead figures, choose the one with least '
                    'regret: %s.' % (len(safe), view, self.label(best)))
        if len(safe) == len(self.mechanisms):
            c = min(self.mechanisms, key=lambda m: self.overhead[m])
            return ('Faults are immaterial for every mechanism %s (all below %.4g). Choose on overhead alone: %s.'
                    % (view, self.materiality, self.label(c)))
        cheap = min(safe, key=lambda m: (self.overhead[m], dr[m]))
        safest = min(safe, key=lambda m: (dr[m], self.overhead[m]))
        worse = [m for m in self.mechanisms if m not in safe and self.overhead[m] <= self.overhead[cheap]]
        lines.append('%s is the cheapest mechanism whose regret is immaterial %s (%.4g, threshold %.4g).'
                     % (self.label(cheap), view, dr[cheap], self.materiality))
        if worse:
            lines.append('%d mechanism(s) at the same or lower overhead have material regret: %s.'
                         % (len(worse), ', '.join(self.label(m) for m in worse)))
        if safest != cheap:
            dO = self.overhead[safest] - self.overhead[cheap]
            if dO > 0:
                lines.append('The safest mechanism, %s, reduces regret by less than the threshold and costs %.4g more '
                             '%s; it is worth it only if one unit costs less than %.4g.'
                             % (self.label(safest), dO, self.overhead_unit or 'overhead units', (dr[cheap] - dr[safest]) / dO))
        if kappa is not None:
            pick = self.choose(kappa, model)
            lines.append('At %.4g per unit of overhead the rule picks %s.' % (kappa, self.label(pick)))
            span = max(self.overhead[m] for m in safe) - min(self.overhead[m] for m in safe)
            if len(safe) > 1 and kappa * span < self.materiality:
                lines.append('At this price the overhead differences among the %d safe mechanisms cost less than the '
                             'threshold, so the choice among them is trivial.' % len(safe))
        elif len(safe) > 1:
            lines.append('To choose among the %d safe mechanisms, state the price of one unit of overhead and where it '
                         'comes from; without one, the cheapest safe mechanism is the default.' % len(safe))
        return ' '.join(lines)

    # ------------------------------------------------------------------ classical measures
    def measure(self, name):
        """Mean of a measure the system recorded, per (fault model, mechanism), ready for classical_check."""
        return {c: v[name] for c, v in self.measures.items() if name in v}

    def classical_check(self, values: Dict[tuple, float], flag: float, measure: str = 'classical',
                        resolution: Optional[float] = None):
        """Is a cheap measure an adequate guide here? `values[(model, mechanism)]` is the measure (higher = worse)
        and `flag` the value above which a builder would reject the mechanism. Returns, per fault model, the
        measure's precision and recall as a filter for material regret, the misses and false alarms, and Kendall's
        tau-b with the share of tied regret pairs (a high share makes tau uninformative)."""
        res = resolution if resolution is not None else self.materiality / 100.0
        res = res if res > 0 else 1e-12
        out = {}
        for fm in self.models:
            ms = self.mechanisms
            mat = {m for m in ms if self.material(fm, m)}
            flg = {m for m in ms if values[(fm, m)] > flag}
            tp = len(mat & flg)
            dr = [self.mean(fm, m) for m in ms]
            out[fm] = dict(measure=measure,
                           precision=tp / len(flg) if flg else float('nan'),
                           recall=tp / len(mat) if mat else float('nan'),
                           misses=sorted(map(str, mat - flg)), false_alarms=sorted(map(str, flg - mat)),
                           tau_b=kendall_tau_b([values[(fm, m)] for m in ms], np.round(np.array(dr) / res) * res),
                           tied_share=tie_share(dr, res))
        return out

    # ------------------------------------------------------------------ output
    def report(self, kappa: Optional[float] = None) -> str:
        w = max(len(self.label(m)) for m in self.mechanisms)
        head = '%-*s %12s' % (w, 'mechanism', 'overhead') + ''.join(' %22s' % fm[:22] for fm in self.models)
        lines = ['FaultRegret study: %s' % self.name,
                 'fault-free twin: mean cost %.4g over %d scenarios; materiality threshold %.4g'
                 % (self.twin.mean(), len(self.twin), self.materiality),
                 'regret = mean cost increase over the twin, with 95%% BCa intervals (%d replicates%s)'
                 % (self.boot, ', two-level' if self.inner else ''), '', head]
        for m in self.mechanisms:
            o = self.overhead.get(m)
            row = '%-*s %12s' % (w, self.label(m), '%.4g' % o if o is not None else '-')
            for fm in self.models:
                lo, hi = self.interval(fm, m)
                cell = '%s%.3g [%.3g, %.3g]' % ('*' if self.material(fm, m) else ' ', self.mean(fm, m), lo, hi)
                row += ' %22s' % cell
            lines.append(row)
        lines += ['(* material)', '']
        if self.overhead:
            f = self.frontier()
            lines.append('robust frontier: ' + ' -> '.join(self.label(x['mechanism']) for x in f))
            for be in self.break_even():
                lines.append('  %s -> %s worth it above %.4g per unit of overhead [%.4g, %.4g]'
                             % (self.label(be['cheaper']), self.label(be['protective']), be['price'], *be['ci']))
            lines.append('')
        lines.append('verdict: ' + self.verdict(kappa))
        return '\n'.join(lines)

    def to_dict(self):
        return dict(name=self.name, materiality=self.materiality, twin_mean=float(self.twin.mean()),
                    scenarios=int(len(self.twin)), overhead_unit=self.overhead_unit,
                    rows=[{k: (v if not isinstance(v, tuple) else list(v)) for k, v in r.items()} for r in self.table()])
