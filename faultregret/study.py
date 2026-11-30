"""The FaultRegret core: paired runs with common random numbers, fault-induced regret, and the selection rule.

A study needs four things from you (the adapter):

    system(scenario, mechanism, faults, streams) -> cost      what your system costs over one scenario
                                                   (or (cost, {measure: value}) to record classical measures too)
    scenarios                                                 the workload: seasons, days, traces, user sessions...
    mechanisms                                                the fault-tolerance options you are choosing between
    fault_models                                              how faults reach the system, one or more models

`faults` is None for the fault-free twin and a FaultModel otherwise. `streams(name)` returns a random generator
that is identical for the twin and for every mechanism and fault model of the same scenario, so the only thing that
differs between paired runs is the mechanism and the faults (common random numbers). Use one named stream per
source of randomness (for example 'demand', 'arrivals', 'outcomes') and the pairing survives any branching in your
code.

Regret of a mechanism under a fault model = mean over scenarios of [cost with faults - cost of the fault-free
twin]. It is a counterfactual cost increase, not regret against the best action in hindsight, and it can be
negative when a fault happens to help.
"""
import zlib
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Hashable, List, Optional, Sequence

import numpy as np

from .result import Result


class Streams:
    """Named random streams for one scenario: streams('x') always restarts the same sequence."""

    def __init__(self, seed: int, scenario: int):
        self.seed, self.scenario = int(seed), int(scenario)

    def __call__(self, name: str) -> np.random.Generator:
        return np.random.default_rng([self.seed, self.scenario, zlib.crc32(name.encode())])


class FaultModel:
    """How faults reach the system. Subclass it, or use Replay for outcomes you measured.

    outcome(mechanism, u) returns what one fault does to a system using `mechanism`, from a uniform draw u that the
    caller takes from a common stream, so that the same fault hits every mechanism at the same quantile.
    resample(rng) returns a copy whose measured outcomes are resampled (for the two-level bootstrap); models
    without measured outcomes return themselves.
    """
    name = 'faults'

    def outcome(self, mechanism: Hashable, u: float) -> Any:
        raise NotImplementedError

    def resample(self, rng: np.random.Generator) -> 'FaultModel':
        return self


class Replay(FaultModel):
    """Measured fault outcomes, replayed: outcomes[mechanism] is a list of observed outcomes (from fault injection,
    incident logs or tests). Outcome k of n is returned for u in [k/n, (k+1)/n)."""

    def __init__(self, name: str, outcomes: Dict[Hashable, Sequence[Any]]):
        self.name = name
        self.outcomes = {m: list(v) for m, v in outcomes.items()}
        for m, v in self.outcomes.items():
            if not v:
                raise ValueError('no outcomes for mechanism %r in fault model %r' % (m, name))

    def outcome(self, mechanism, u):
        v = self.outcomes[mechanism]
        return v[min(int(u * len(v)), len(v) - 1)]

    def resample(self, rng):
        return Replay(self.name, {m: [v[i] for i in rng.integers(0, len(v), len(v))] for m, v in self.outcomes.items()})


@dataclass
class Study:
    system: Callable[..., float]
    scenarios: Sequence[Any]
    mechanisms: Sequence[Hashable]
    fault_models: Sequence[FaultModel]
    overhead: Optional[Dict[Hashable, float]] = None     # what each mechanism costs to run, in `overhead_unit`
    overhead_unit: str = ''
    materiality: Optional[float] = None                  # regret below this is immaterial; default 5% of twin cost
    name: str = 'study'
    seed: int = 0
    batch: bool = False          # True: system(mechanism, faults, seed) returns one cost per scenario (vectorized)
    labels: Dict[Hashable, str] = field(default_factory=dict)

    def _costs(self, mechanism, faults, record=None):
        if self.batch:
            out = self.system(mechanism, faults, self.seed)
            c, meas = (out if isinstance(out, tuple) else (out, {}))
            c = np.asarray(c, float)
            if c.shape != (len(self.scenarios),):
                raise ValueError('batch system must return one cost per scenario')
            if record is not None:
                record.update({k: float(np.mean(v)) for k, v in meas.items()})
            return c
        costs, meas = [], {}
        for i, s in enumerate(self.scenarios):
            out = self.system(s, mechanism, faults, Streams(self.seed, i))
            c, mv = (out if isinstance(out, tuple) else (out, {}))
            costs.append(float(c))
            for k, v in mv.items():
                meas.setdefault(k, []).append(float(v))
        if record is not None:
            record.update({k: float(np.mean(v)) for k, v in meas.items()})
        return np.array(costs)

    def evaluate(self, boot: int = 2000, inner: int = 0, progress: Optional[Callable[[str], None]] = None) -> Result:
        """Run the twin and every (fault model, mechanism) pair; return a Result.

        boot   bootstrap replicates over scenarios for every interval (BCa).
        inner  if > 0, also resample each fault model's measured outcomes `inner` times (two-level bootstrap), so
               intervals reflect how many outcomes were measured as well as how many scenarios were run.
        """
        say = progress or (lambda s: None)
        measures: Dict[tuple, Dict[str, float]] = {}
        twin = self._costs(self.mechanisms[0], None)
        say('twin: mean cost %.4g over %d scenarios' % (twin.mean(), len(twin)))
        regret: Dict[tuple, np.ndarray] = {}
        for fm in self.fault_models:
            for m in self.mechanisms:
                measures[(fm.name, m)] = {}
                regret[(fm.name, m)] = self._costs(m, fm, measures[(fm.name, m)]) - twin
                say('%s | %s: regret %.4g' % (fm.name, self.labels.get(m, m), regret[(fm.name, m)].mean()))
        inner_draws: List[Dict[tuple, np.ndarray]] = []
        if inner:
            rng = np.random.default_rng([self.seed, 7919])
            for r in range(inner):
                draws = {}
                for fm in self.fault_models:
                    fr = fm.resample(rng)
                    for m in self.mechanisms:
                        draws[(fm.name, m)] = self._costs(m, fr) - twin
                inner_draws.append(draws)
                say('inner replicate %d/%d' % (r + 1, inner))
        mat = self.materiality if self.materiality is not None else 0.05 * float(twin.mean())
        return Result(name=self.name, mechanisms=list(self.mechanisms), models=[f.name for f in self.fault_models],
                      twin=twin, regret=regret, inner=inner_draws, overhead=dict(self.overhead or {}),
                      overhead_unit=self.overhead_unit, materiality=mat, boot=boot, seed=self.seed,
                      labels=dict(self.labels), measures=measures)
