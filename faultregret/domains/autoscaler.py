"""Domain plug-in: a cloud autoscaler fed by a metrics stream over real TCP, with transport-level faults.

World    real AWS CloudWatch load traces (NAB benchmark, realAWSCloudwatch; 5-minute samples, ~14 days each).
         Each trace is scaled so its mean load is `mean_instances` instance-equivalents.
System   metrics agent --TCP--> fault proxy --TCP--> autoscaler. The agent sends one sample per 5-minute
         interval. The autoscaler keeps an EWMA (alpha 0.5) of the samples it receives, in arrival order, and
         every interval provisions ceil(1.2 * estimate) instances for the next interval.
Cost     per interval: instance cost per instance + SLA penalty per unit of load not served.
Faults   (F3 network, F2 freshness) injected by the proxy on real sockets, as Toxiproxy does:
           outage   drop all samples for a window (Poisson, one a day on average)
           loss     drop each sample with a probability
           delay    hold each sample for k intervals (stale but complete)
           jitter   hold each sample for a uniform 0..k intervals (stale and reordered)
           reset    close the connection every k intervals; the autoscaler reconnects after 2 intervals and
                    samples in flight are lost
         Time is compressed: one 5-minute interval is one step of the driver; every byte still crosses sockets.
Classical measures: share of samples lost, mean staleness of the newest sample at decision time, and the
         RMSE of the autoscaler's load estimate (accuracy).
"""
import glob
import json
import math
import os
import random
import socket

import numpy as np

TRACES = ['ec2_cpu_utilization_24ae8d', 'ec2_cpu_utilization_53ea38', 'ec2_cpu_utilization_5f5533', 'ec2_cpu_utilization_77c1ca',
          'ec2_cpu_utilization_825cc2', 'ec2_cpu_utilization_ac20cd', 'ec2_cpu_utilization_c6585a', 'ec2_cpu_utilization_fe7f93',
          'elb_request_count_8c0756', 'rds_cpu_utilization_cc0c53', 'rds_cpu_utilization_e47b3b', 'grok_asg_anomaly',
          'ec2_network_in_257a54', 'ec2_network_in_5abac7']

CONFIGS = [('outage', 6), ('outage', 24), ('outage', 96),          # 30 min, 2 h, 8 h
           ('loss', 0.05), ('loss', 0.2), ('loss', 0.5),
           ('delay', 1), ('delay', 3), ('delay', 6),
           ('jitter', 2), ('jitter', 6), ('jitter', 12),
           ('reset', 48), ('reset', 12), ('reset', 6)]         # every 4 h, 1 h, 30 min


def load_traces(data_dir, mean_instances=8.0):
    out = {}
    for name in TRACES:
        p = os.path.join(data_dir, name + '.csv')
        v = np.array([float(l.split(',')[1]) for l in open(p).read().strip().split('\n')[1:]])
        v = np.clip(v, 0, None)
        out[name] = v / v.mean() * mean_instances
    return out


def _pair():
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('127.0.0.1', 0)); srv.listen(1)
    a = socket.create_connection(srv.getsockname()); b, _ = srv.accept(); srv.close()
    for s in (a, b):
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    b.setblocking(False)
    return a, b


class Proxy:
    """Reads samples from the agent socket and forwards them to the autoscaler socket, applying the fault."""
    def __init__(self, kind, level, T, rng):
        self.kind, self.level, self.rng = kind, level, rng
        self.agent_tx, self.agent_rx = _pair()          # agent -> proxy
        self._connect_down()
        self.held = []                                  # (release_step, line)
        self.buf = b''
        self.down_until = -1
        self.outage = np.zeros(T, bool)
        if kind == 'outage':
            t = 0
            while True:
                t += int(rng.expovariate(1 / 288.0))     # one a day on average (288 intervals)
                if t >= T: break
                self.outage[t:t + level] = True

    def _connect_down(self):
        self.down_tx, self.down_rx = _pair()            # proxy -> autoscaler

    def step(self, i):
        try:
            while True:
                chunk = self.agent_rx.recv(65536)
                if not chunk: break
                self.buf += chunk
        except BlockingIOError:
            pass
        *lines, self.buf = self.buf.split(b'\n')
        for ln in lines:
            if not ln: continue
            k, lv = self.kind, self.level
            if k == 'outage' and self.outage[i]: continue
            if k == 'loss' and self.rng.random() < lv: continue
            if k == 'reset' and i < self.down_until: continue                       # connection down: in-flight lost
            d = lv if k == 'delay' else (self.rng.randint(0, lv) if k == 'jitter' else 0)
            self.held.append((i + d, ln))
        if self.kind == 'reset' and i > 0 and i % self.level == 0:
            self.down_tx.close(); self.held = []; self.down_until = i + 2             # reset; reconnect after 2 intervals
            self._connect_down(); self.reconnected = True
        out = [ln for (r, ln) in self.held if r <= i and i >= self.down_until]
        self.held = [(r, ln) for (r, ln) in self.held if not (r <= i and i >= self.down_until)]
        if out:
            self.down_tx.sendall(b'\n'.join(out) + b'\n')


class Autoscaler:
    def __init__(self, est0):
        self.est = est0; self.newest = -1; self.buf = b''; self.got = 0

    def step(self, rx):
        try:
            while True:
                chunk = rx.recv(65536)
                if not chunk: break
                self.buf += chunk
        except (BlockingIOError, OSError):
            pass
        *lines, self.buf = self.buf.split(b'\n')
        for ln in lines:
            if not ln: continue
            m = json.loads(ln)
            self.est = 0.5 * m['v'] + 0.5 * self.est            # arrival order (no timestamp check)
            self.newest = max(self.newest, m['t']); self.got += 1
        return math.ceil(1.2 * self.est)


def run(load, kind=None, level=None, seed=0, inst_cost=1.0, penalty=10.0):
    """Returns cost and classical measures for one trace under one fault configuration (kind None = fault-free)."""
    T = len(load)
    rng = random.Random(seed)
    px = Proxy(kind, level, T, rng) if kind else Proxy('none', 0, T, rng)
    a = Autoscaler(load[0])
    rx = px.down_rx
    n_prev = math.ceil(1.2 * load[0]); cost = 0.0; stale = []; err = []
    for i in range(T):
        px.agent_tx.sendall(json.dumps(dict(t=i, v=float(load[i]))).encode() + b'\n')
        px.step(i)
        if rx is not px.down_rx:                        # autoscaler follows the proxy's reconnection
            rx = px.down_rx
        n = a.step(rx)
        cost += inst_cost * n_prev + penalty * max(0.0, load[i] - n_prev)
        stale.append(i - a.newest if a.newest >= 0 else i + 1)
        err.append(a.est - load[i])
        n_prev = n
    for s in (px.agent_tx, px.agent_rx, px.down_tx, px.down_rx):
        try: s.close()
        except Exception: pass
    return dict(cost=cost, lost=1 - a.got / T, staleness=float(np.mean(stale)), rmse=float(np.sqrt(np.mean(np.square(err)))))
