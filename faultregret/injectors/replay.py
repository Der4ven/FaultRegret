"""Injector plug-in: replay crash outcomes recorded by the LazyFS injector.

Each row is one injected power loss: design, model, acked, recovered, status ('ok'|'empty'|'corrupt'), lost.
Replay is deterministic and runs on any machine (macOS included); the live injector writes the same format.
"""
import json

import numpy as np


class Outcomes:
    def __init__(self, rows):
        self.rows = rows
        self.total = np.array([r['status'] != 'ok' for r in rows])
        self.lost = np.array([r['lost'] if r['status'] == 'ok' else 0 for r in rows], float)

    # classical measures, higher = worse
    def updates_lost(self):
        """Mean acknowledged updates lost, counting a total loss as all acknowledged updates."""
        return float(np.mean([r['lost'] if r['status'] == 'ok' else r['acked'] for r in self.rows]))

    def inconsistency(self):
        """Share of crashes that do not recover a valid state (the crash-consistency view)."""
        return float(np.mean([r['status'] != 'ok' for r in self.rows]))

    def summary(self):
        ok = ~self.total
        return dict(crashes=len(self.rows), p_total_loss=float(self.total.mean()),
                    mean_lost_when_valid=float(self.lost[ok].mean()) if ok.any() else None,
                    p_corrupt=float(np.mean([r['status'] == 'corrupt' for r in self.rows])),
                    updates_lost=self.updates_lost(), inconsistency=self.inconsistency())


class Injector:
    name = 'replay'

    def __init__(self, data, **_):
        self.path = data
        self.rows = json.load(open(data))

    def outcomes(self, design, model):
        rows = [r for r in self.rows if r['design'] == design and r['model'] == model]
        if not rows:
            raise KeyError('no recorded crashes for %s under %s' % (design, model))
        return Outcomes(rows)

    def models(self):
        return sorted({r['model'] for r in self.rows}, key=['posix', 'writeback'].index)
