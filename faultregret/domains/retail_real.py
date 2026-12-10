"""Domain plug-in v2: a store replenishment advisor on real demand, real prices and a real update stream.

World    M5 Walmart data (scripts/prepare_m5_v2.py): an item's daily sales in one store over a 120-day
         season, its shelf price, and the store-wide stream of sales that all update the same state store.
Decision every evening, an order-up-to quantity for next morning (lead time 1 day, daily review):
         S = f + z * sigma, z = Phi^-1(c_s / (c_s + c_h)); q = max(0, S - recorded stock).
         Three standard forecasters (the decision-model branch): 'ma7' moving average, 'ses' exponential
         smoothing (alpha 0.2), 'seasonal' moving average with day-of-week indices from the previous season.
Cost     per unit short: lost gross profit c_s = m * price; per unit-day held: c_h = h * unit cost / 365,
         unit cost = (1 - m) * price. m = gross margin, h = annual carrying rate.
State    recorded stock and recorded daily sales (28 days), persisted after every sale in the store.
Faults   on a crash day, at a uniform time of day, the state store loses its last L store-wide updates
         (L drawn from measured LazyFS crash outcomes); each lost update belongs to this item with probability
         equal to the item's share of the store's sales that day. A crash outcome that leaves no usable state,
         or rolls the store back to its installation state, restarts the advisor from its configuration.
         A physical count corrects recorded stock every `count_every` days.
All runs are paired: faulted and fault-free runs replay the same demand, and every design sees the same crash
times and the same random numbers (common random numbers).
"""
import numpy as np
from scipy.stats import norm

PHASES = ['weekday', 'weekend', 'event day']
HIST = 28


def load(path, episodes=None, item_stream=False):
    z = np.load(path, allow_pickle=True)
    W = {k: z[k] for k in z.files}
    if episodes:
        W = {k: v[:episodes] for k, v in W.items()}
    W = {k: (v.astype(float) if v.dtype.kind == 'f' else v) for k, v in W.items()}
    W['istream'] = np.full(len(W['D']), bool(item_stream))
    if item_stream:                       # each item has its own state store: the update stream is its own sales
        W['S'] = W['D'].copy()
    return W


OPEN_SECONDS = 16 * 3600      # trading hours per day: converts a loss measured in seconds into store updates


class Faults:
    """Per (design, model) cell: measured crash outcomes as (unusable flag, store updates lost).
    Rows from the LazyFS campaign count losses in updates. Rows from the real-platform campaign (key 'rate') count
    them in seconds of updates, because kernel writeback is driven by time: on a crash day the loss is converted to
    store updates at that day's update rate (store-wide sales / trading seconds)."""
    def __init__(self, rows):
        real = bool(rows) and 'rate' in rows[0]
        # Under LazyFS's semantics a recovered installation state is a reversion that persists (nothing else will
        # be written back), so it restarts the advisor. On a real platform a trial that recovers its initial state
        # lost every update since the trial began, a loss of that many seconds in steady state, priced as such.
        self.unusable = np.array([(r['status'] != 'ok') or (r['recovered'] == 0 and not real) for r in rows])
        # updates lost counted from the last update issued (an update in flight at the crash is lost too)
        self.lost = np.array([max(0, r['stop_event'] - r['recovered']) if r['status'] == 'ok' else 0 for r in rows], float)
        # Real-platform losses are counted in updates of the record at the campaign's update rate: the record is read
        # as the store's update stream at that rate (a store busier than the M5 stores at one update per second).
        # Set lost_sec instead to convert losses in seconds at each day's own store rate.
        self.lost_sec = None
        self.n = len(rows)


def simulate(W, faults=None, model='ses', margin=0.237, carry=0.25, lam=1 / 30, count_every=14, seed=2026,
             onset=None, outcome_idx=None, return_parts=False, rand=None, restart='config', trace=None):
    """trace: optional list; one dict per day is appended for the first episode (true and recorded stock, demand,
    lost sales, order, cost), for visualization.
    restart: 'config' re-installs the configured stock record after an unusable state; 'recount' assumes the
    operator recounts physical stock on restart (the forecast state still restarts from configuration)."""
    D, S, P = W['D'], W['S'], W['P']
    N, T = D.shape
    price = W['price']
    cs = margin * price
    ch = carry * (1 - margin) * price / 365.0
    z = norm.ppf(cs / (cs + ch))
    base = W['base']
    prev = W['prev']
    sd0 = np.maximum(prev[:, -HIST:].std(axis=1, ddof=1), 1.0)
    # day-of-week indices from the previous season (configuration time, no look-ahead)
    dow, pdow = W['dow'].astype(int), (W['dow'].astype(int) - 0)
    pdow = (dow[:, :1] - (np.arange(T, 0, -1)[None, :] % 7)) % 7   # weekday of each previous-season day
    idx = np.ones((N, 7))
    for k in range(7):
        m_ = np.where(pdow == k, prev, np.nan)
        idx[:, k] = np.nanmean(m_, axis=1) / np.maximum(prev.mean(axis=1), 1e-9)
    idx = np.nan_to_num(idx, nan=1.0)
    stock0 = np.ceil(base + z * sd0)
    I = stock0.copy(); recI = stock0.copy()
    hist = np.repeat(base[:, None], HIST, axis=1)
    lvl = base.copy()
    q_prev = np.zeros(N); cost = np.zeros(N)
    if rand is None:
        rand = draws(N, T, seed)
    U, TAU, PICK, BIN = rand
    crashes = 0
    item = bool(W['istream'][0]) if 'istream' in W else False
    RING = 16
    r_rec = np.zeros((RING, N)); r_hist = np.zeros((RING, N, HIST)); r_lvl = np.zeros((RING, N)); r_sales = np.zeros((RING, N))
    for t in range(T):
        I += q_prev; recI += q_prev
        sales = np.minimum(I, D[:, t]); short = D[:, t] - sales; I -= sales
        recI -= sales
        h_before, l_before = hist.copy(), lvl.copy()
        hist = np.roll(hist, -1, axis=1); hist[:, -1] = sales
        lvl = 0.2 * sales + 0.8 * lvl
        if faults is not None:
            cr = (U[:, t] < lam) & (True if onset is None else (P[:, t] == onset))
            if cr.any():
                crashes += int(cr.sum())
                o = (PICK[:, t] % faults.n) if outcome_idx is None else outcome_idx[PICK[:, t] % len(outcome_idx)]
                unus = cr & faults.unusable[o]
                if faults.lost_sec is not None:      # time-based loss: seconds x the stream's rate that day
                    rate_t = (D[:, t] if item else S[:, t]) / OPEN_SECONDS
                    L = np.where(cr & ~unus, np.round(faults.lost_sec[o] * rate_t), 0.0)
                else:
                    L = np.where(cr & ~unus, faults.lost[o], 0.0)
                tau = TAU[:, t]
                if item:
                    # exact rollback of the item's own update stream: each day is its sales, then the end-of-day
                    # update (count, order); rolling back past it loses the order record and merges the days
                    p_ = np.floor(tau * sales)
                    within = cr & ~unus & (L <= p_)
                    recI = np.where(within, recI + L, recI)
                    hist[:, -1] = np.where(within, hist[:, -1] - L, hist[:, -1])
                    lvl = np.where(within, lvl - 0.2 * L, lvl)
                    rem = np.where(cr & ~unus & ~within, L - p_, 0.0)
                    done = ~(rem > 0)
                    for k in range(1, RING):
                        if done.all() or t - k < 0: break
                        j = (t - k) % RING
                        hit = ~done & (rem <= 1 + r_sales[j])
                        r = np.maximum(rem - 1, 0)
                        merged = (r_sales[j] - r) + (sales - p_)
                        hk = np.concatenate([r_hist[j][:, 1:], merged[:, None]], axis=1)
                        recI = np.where(hit, r_rec[j] + r - (sales - p_), recI)
                        hist = np.where(hit[:, None], hk, hist)
                        lvl = np.where(hit, 0.2 * merged + 0.8 * r_lvl[j], lvl)
                        rem = np.where(~done & ~hit, rem - 1 - r_sales[j], rem)
                        done = done | hit
                    unus = unus | (cr & ~done)                    # rolled back beyond the ring: treat as restart
                else:
                    # store-wide stream: lost store updates are thinned into this item's lost sales
                    avail = [S[:, t] * tau] + [S[:, t - k] if t - k >= 0 else np.zeros(N) for k in range(1, 7)]
                    own = [sales * tau] + [hist[:, -1 - k] for k in range(1, 7)]
                    rem = L.copy(); restore = np.zeros(N)
                    for k in range(7):
                        lk = np.minimum(rem, avail[k]); rem -= lk
                        share = np.where(avail[k] > 0, own[k] / np.maximum(avail[k], 1e-9), 0.0)
                        mu = lk * np.clip(share, 0, 1); var = mu * (1 - np.clip(share, 0, 1))
                        u = np.clip(np.round(mu + np.sqrt(var) * norm.ppf(np.clip(BIN[:, t, k], 1e-6, 1 - 1e-6))), 0, own[k])
                        u = np.where(lk > 0, u, 0.0)
                        hist[:, -1 - k] -= u; restore += u
                        lvl -= 0.2 * (0.8 ** k) * u
                    recI += restore
                # unusable state: restart from configuration at the crash time, then record the rest of the day
                rest = sales - np.floor(tau * sales) if item else sales * (1 - tau)
                recI = np.where(unus, (I if restart == 'recount' else stock0 - rest), recI)
                hist = np.where(unus[:, None], np.concatenate([np.repeat(base[:, None], HIST - 1, axis=1), rest[:, None]], axis=1), hist)
                lvl = np.where(unus, 0.2 * rest + 0.8 * base, lvl)
        j = t % RING
        r_rec[j] = recI; r_hist[j] = h_before; r_lvl[j] = l_before; r_sales[j] = sales   # state before the day's
        if (t + 1) % count_every == 0:                                                     # count and order updates
            recI = I.copy()
        sd = np.maximum(hist.std(axis=1, ddof=1), 1.0)
        nxt = (t + 1) if t + 1 < T else t
        if model == 'ma7':
            f = hist[:, -7:].mean(axis=1)
        elif model == 'ses':
            f = np.maximum(lvl, 0)
        else:   # seasonal
            ds = hist[:, -7:] / np.take_along_axis(idx, (dow[:, t - 6:t + 1] if t >= 6 else np.tile(dow[:, :1], 7)), axis=1).clip(0.2)
            f = ds.mean(axis=1) * idx[np.arange(N), dow[:, nxt]]
        Sx = f + z * sd
        q_prev = np.maximum(0.0, np.ceil(Sx - recI))          # whole units
        cost += cs * short + ch * I
        if trace is not None:
            trace.append(dict(day=t, stock=float(I[0]), recorded=float(recI[0]), demand=float(D[0, t]), short=float(short[0]),
                              order=float(q_prev[0]), cost=float(cs[0] * short[0] + ch[0] * I[0])))
    if return_parts:
        return cost, crashes
    return cost


def draws(N, T, seed):
    rng = np.random.default_rng(seed)
    return rng.random((N, T)), rng.random((N, T)), rng.integers(0, 10 ** 9, (N, T)), rng.random((N, T, 7))


def exposure(W, phase):
    return float((W['P'] == phase).sum(axis=1).mean())
