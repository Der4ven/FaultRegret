# Common decisions, faults and outcome classes

Starting points for step 4. Replace every number with the user's evidence where possible.

## Persisting application state (files, embedded databases)

Options: overwrite in place; write a temp file and `rename`; append-only log; SQLite (WAL or rollback journal,
`synchronous` OFF / NORMAL / FULL / EXTRA); each with `fsync` per update, periodic `fsync` every k updates, or none.

Faults: process crash, kernel crash, power loss.

Outcome classes after a power loss: nothing lost / last few seconds lost / last committed transaction lost /
state unusable (empty or corrupt file) / state valid but old.

What platforms do on power loss: overwrite in place without `fsync` can leave an **empty file**; rename without
`fsync` can too on file systems that do not force data out before the rename (XFS, ext4 with `noauto_da_alloc`),
while default ext4's `auto_da_alloc` heuristic narrows the window without closing it. The risk grows with the update
rate, so a slowly updated record can pass every test and still fail in production. Designs that leave durability to
writeback otherwise lose the last seconds. SQLite's rollback journal with `synchronous=FULL` can lose the
transaction committed just before the power loss, as SQLite documents (EXTRA syncs the directory in DELETE mode).
Rename with `fsync` of the file but not the directory can lose the last update. A tool that models POSIX semantics
is a model, not a platform: it can both overstate and hide these losses.

## Calling a flaky dependency (retries, timeouts, hedging, fallbacks)

Options: no retry; immediate retries; exponential backoff with jitter; hedged requests; circuit breaker; queue and
complete later; serve a fallback.

Faults: short blips (seconds), incidents (minutes to hours), slow responses, rate limiting.

Outcome classes per request: success / success after delay / failure shown to the user / duplicate side effect
(if not idempotent).

## Backups and point-in-time recovery

Options: daily snapshot; hourly; continuous WAL archiving / PITR; cross-region copy.

Faults: accidental deletion, bad migration, ransomware, region loss.

Outcome classes: restored with loss of the last N hours / restored after a long delay / not restorable.
Recovery cost often dominates: time to restore x cost per hour of downtime + re-entry of lost data.

## Replication, multi-AZ and failover

Options: single instance; standby replica (async / sync); multi-AZ; multi-region.

Faults: instance failure, AZ outage, region outage, split brain on failover.

Outcome classes: no effect / downtime of D minutes / loss of the last seconds of async writes / inconsistent data
needing reconciliation.

## Message delivery (queues, webhooks)

Options: at-most-once; at-least-once with idempotent consumers; exactly-once (transactional outbox); dead-letter
queue with alerting.

Faults: consumer crash mid-message, broker failover, poison messages.

Outcome classes: message lost / processed twice / delayed / stuck until a human looks.

## Caching and freshness

Options: no cache; TTL t; write-through; invalidation on write.

Faults: stale reads, cache stampede after expiry, cache node loss.

Outcome classes: correct / stale by up to t (cost depends on what decisions use the value) / overload of the
origin.

## Deploys

Options: direct deploy; canary; blue-green; feature flags with instant rollback.

Faults: bad release, bad config, bad migration.

Outcome classes: caught in canary / partial impact for T minutes / full outage / data written in a bad format.
