"""FaultRegret: decision support for choosing fault-tolerance mechanisms by what their faults cost.

    import faultregret as fr
    study = fr.Study(system=..., scenarios=..., mechanisms=..., fault_models=[...], overhead={...})
    result = study.evaluate()
    print(result.report())

See docs/guide.md for how to fill in a study for your own system.
"""
from .result import Result
from .stats import bca, kendall_tau_b, mean_ci
from .study import FaultModel, Replay, Streams, Study

__version__ = '0.1.0'
__all__ = ['Study', 'FaultModel', 'Replay', 'Streams', 'Result', 'bca', 'mean_ci', 'kendall_tau_b']
