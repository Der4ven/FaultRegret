# Worked examples

## 1. Retry policy for a payment API

A checkout service makes about 4,000 checkouts a day and calls a payment API that has about 30 short blips a day
(about 3 s each) and two incidents a day of about a minute. A failed checkout loses its margin ($4–8).

Options: no retry; 3 immediate retries; 3 retries with backoff (1, 2, 4 s); a hedged second request after 0.5 s
($48 a month in extra calls); backoff, then accept the order and authorize later ($20 a month to run; 1–5% of
deferred payments are later declined, losing a $24 basket).

The spec is `assets/study-template.json`. Result (USD per month, threshold $300):

| Option | Blips | Incidents | Worst case |
|---|---|---|---|
| No retry | **721** | **1,024** | 1,024 |
| 3 immediate retries | **685** | **1,024** | 1,024 |
| Backoff | 199 | **962** | 962 |
| Hedged request | **613** | **1,014** | 1,014 |
| Backoff, then authorize later | 32 | 116 | 116 |

Verdict: only deferral is safe once incidents are included; backoff alone is enough if incidents are rare. The
usual rule "reject a policy that fails more than 150 checkouts a month" accepts all four retry policies under blips,
though three of them cost $600–700 a month: counting failures misses that each failure costs a margin.

## 2. How an application should persist a small record

An application keeps a small record (stock levels, a cursor, a session table) that every event updates, and acts
on it. Options range from overwrite or rename without `fsync`, through an append-only log with periodic `fsync`,
to `fsync` or `O_DSYNC` on every update and SQLite in its journal modes.

What matters is the outcome class, not the number of updates lost:

- Losing the last few seconds of updates is usually cheap when something later reconciles the record (a recount,
  a replay, a periodic sync with a source of truth).
- An **empty or unusable** record, or one that silently reverts to an old state, is expensive: the application acts
  on a wrong record until someone notices.

Measured on real Linux file systems with block-level power-loss snapshots (kernel defaults unless named):
truncate-and-overwrite without `fsync` left an empty file even on default ext4 (at one update per second); rename
without `fsync` left one on XFS and on ext4 with `noauto_da_alloc` in every crash, and on default ext4 in about one
crash in six; Btrfs produced none; designs that leave durability to
writeback otherwise lost the last seconds; SQLite's rollback journal with `synchronous=FULL` lost the transaction
committed just before the power loss, as its documentation warns (EXTRA syncs the directory).

So the decision usually comes down to: never overwrite in place without `fsync`, and never rename without `fsync`
if the code may run on a platform without the ext4 heuristic (testing on default ext4 alone will not reveal it); among the remaining designs, the choice is often trivial for a low-rate record
(the overhead differences are worth less than the threshold), and only a priced overhead (flash wear on an
embedded device, latency on a hot path) makes it a real trade-off. A replenishment study on 3,073 real Walmart
seasons priced an empty record at up to $108 per item-season (up to eight times a normal season) and a few lost
seconds at fractions of a cent; among the 17 designs that avoid the two unsafe idioms the choice was trivial.

## 3. Backup frequency for a startup database

A startup's Postgres database takes about 20,000 writes a day. About twice a year someone deletes data by mistake
or a migration goes wrong, and the database is restored. Lost hours of writes cost about $200 an hour to re-enter
or make good with customers; an hour of downtime during the restore costs about $500.

| Option | Overhead | Data lost per event | Restore time | Regret per month |
|---|---|---|---|---|
| Daily snapshot (included) | $0 | 12 h on average | 1 h | (1/6) × (12 × 200 + 500) ≈ **$483** |
| Hourly snapshots | $15 | 0.5 h | 1 h | (1/6) × (0.5 × 200 + 500) ≈ $100 |
| Point-in-time recovery | $40 | ≈ 0 | 1.5 h | (1/6) × (1.5 × 500) ≈ $125 |

With a $200 a month threshold, hourly snapshots and point-in-time recovery are both safe. Their overhead
difference ($25 a month) is below the threshold, so the choice between them is trivial: take the cheaper, or point-
in-time recovery if a quieter restore matters. The usual rule "RPO of five minutes" would choose point-in-time
recovery only; here that is harmless over-engineering. The decision would change if mistakes became monthly
(daily snapshots then cost about $2,900 a month) or if a lost hour of data cost much more (regulated records):
those are the numbers to pin down.
