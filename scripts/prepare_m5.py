"""Build real-demand episodes for the retail plug-in from the M5 (Walmart) dataset.

Source: M5 Forecasting competition data (Makridakis et al. 2022), daily unit sales of 3,049 products in
10 Walmart stores (CA, TX, WI), 2011-01-29 to 2016-05-22, mirrored by Nixtla:
  https://raw.githubusercontent.com/Nixtla/m5-forecasts/main/datasets/m5.zip
Usage: python scripts/prepare_m5.py M5_DIR [-o data/m5_episodes.npz]

Episodes: every item-store series with mean daily sales >= MIN_MEAN, cut into consecutive non-overlapping
120-day seasons. A season is kept if the item sold throughout (no run of >= MAX_ZERO_RUN zero-sale days) and
a previous season exists. The advisor is configured from the previous season only (no look-ahead):
base = its mean daily sales, initial stock = 1.5 x base.
Phase of each day: 0 weekday (Mon-Thu), 1 weekend (Fri-Sun), 2 event day (holidays, sporting, cultural, religious).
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
    ap.add_argument('m5_dir'); ap.add_argument('-o', '--out', default='data/m5_episodes.npz')
    a = ap.parse_args()
    cal = pd.read_csv(os.path.join(a.m5_dir, 'calendar.csv'), parse_dates=['date'])
    s = pd.read_csv(os.path.join(a.m5_dir, 'sales_train_evaluation.csv'))
    dcols = [c for c in s.columns if c.startswith('d_')]
    X = s[dcols].to_numpy(float)
    cal = cal.iloc[:len(dcols)]
    dow = cal.date.dt.dayofweek.to_numpy()
    phase = np.where(dow <= 3, 0, 1)
    phase[cal.event_name_1.notna().to_numpy()] = 2
    keep = X.mean(axis=1) >= MIN_MEAN
    D, P, B, meta = [], [], [], []
    nwin = len(dcols) // T
    for i in np.where(keep)[0]:
        for w in range(1, nwin):
            lo, hi = w * T, (w + 1) * T
            d, prev = X[i, lo:hi], X[i, lo - T:lo]
            if longest_zero_run(d) >= MAX_ZERO_RUN or longest_zero_run(prev) >= MAX_ZERO_RUN or prev.mean() <= 0:
                continue
            D.append(d); P.append(phase[lo:hi]); B.append(prev.mean())
            meta.append((s.at[i, 'item_id'], s.at[i, 'store_id'], s.at[i, 'cat_id'], str(cal.date.iloc[lo].date())))
    D, P, B = np.array(D, np.float32), np.array(P, np.int8), np.array(B, np.float32)
    meta = np.array(meta)
    np.savez_compressed(a.out, D=D, P=P, base=B, item=meta[:, 0], store=meta[:, 1], cat=meta[:, 2], start=meta[:, 3])
    print('%d episodes from %d series; mean demand %.1f/day; phase means %s'
          % (len(D), len(set(zip(meta[:, 0], meta[:, 1]))), D.mean(),
             [round(float(D[P == k].mean()), 1) for k in range(3)]))


if __name__ == '__main__':
    main()
