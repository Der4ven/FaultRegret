"""Real-demand episodes v2: adds each item's real shelf price and the store-wide sale stream.

Per episode (one item in one store, one 120-day season):
  D       daily unit sales of the item (demand as recorded by M5)
  P       phase per day: 0 weekday, 1 weekend (Fri-Sun), 2 event day
  base    mean daily sales in the previous season (configuration; no look-ahead)
  price   mean shelf price of the item over the season (M5 sell_prices, weekly)
  S       store-wide unit sales per day over the 3,049 M5 items (the store's update stream)
  dow     day of week (0 = Monday)
  prev    the item's daily sales in the previous season (to configure the seasonal model)
"""
import argparse
import os

import numpy as np
import pandas as pd

T, MIN_MEAN, MAX_ZERO_RUN = 120, 10.0, 7


def longest_zero_run(x):
    best = run = 0
    for v in x:
        run = run + 1 if v == 0 else 0
        best = max(best, run)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('m5_dir'); ap.add_argument('-o', '--out', default='data/m5_episodes_v2.npz')
    a = ap.parse_args()
    cal = pd.read_csv(os.path.join(a.m5_dir, 'calendar.csv'), parse_dates=['date'])
    s = pd.read_csv(os.path.join(a.m5_dir, 'sales_train_evaluation.csv'))
    pr = pd.read_csv(os.path.join(a.m5_dir, 'sell_prices.csv'))
    dcols = [c for c in s.columns if c.startswith('d_')]
    X = s[dcols].to_numpy(float)
    cal = cal.iloc[:len(dcols)].reset_index(drop=True)
    dow = cal.date.dt.dayofweek.to_numpy()
    phase = np.where(dow <= 3, 0, 1); phase[cal.event_name_1.notna().to_numpy()] = 2
    wk = cal.wm_yr_wk.to_numpy()
    store_tot = {st: X[(s.store_id == st).to_numpy()].sum(axis=0) for st in s.store_id.unique()}
    price = pr.set_index(['store_id', 'item_id', 'wm_yr_wk']).sell_price
    keep = X.mean(axis=1) >= MIN_MEAN
    out = {k: [] for k in ['D', 'P', 'base', 'price', 'S', 'dow', 'prev', 'item', 'store', 'cat', 'start']}
    nwin = len(dcols) // T
    for i in np.where(keep)[0]:
        st, it = s.at[i, 'store_id'], s.at[i, 'item_id']
        for w in range(1, nwin):
            lo, hi = w * T, (w + 1) * T
            d, prev = X[i, lo:hi], X[i, lo - T:lo]
            if longest_zero_run(d) >= MAX_ZERO_RUN or longest_zero_run(prev) >= MAX_ZERO_RUN or prev.mean() <= 0:
                continue
            wks = np.unique(wk[lo:hi])
            pv = [price.get((st, it, k_)) for k_ in wks]
            pv = [v for v in pv if v is not None and not np.isnan(v)]
            if not pv:
                continue
            out['D'].append(d); out['P'].append(phase[lo:hi]); out['base'].append(prev.mean()); out['price'].append(np.mean(pv))
            out['S'].append(store_tot[st][lo:hi]); out['dow'].append(dow[lo:hi]); out['prev'].append(prev)
            out['item'].append(it); out['store'].append(st); out['cat'].append(s.at[i, 'cat_id']); out['start'].append(str(cal.date[lo].date()))
    arr = {k: np.array(v, np.float32 if k in ('D', 'base', 'price', 'S', 'prev') else (np.int8 if k in ('P', 'dow') else None))
           for k, v in out.items()}
    np.savez_compressed(a.out, **arr)
    print('%d episodes, %d series; mean demand %.1f/day; median price $%.2f; store stream %.0f units/day'
          % (len(arr['D']), len(set(zip(arr['item'], arr['store']))), arr['D'].mean(), np.median(arr['price']), arr['S'].mean()))


if __name__ == '__main__':
    main()
