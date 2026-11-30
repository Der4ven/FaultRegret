---
tags: [faultregret, playbook]
---
# Persisting application state

Options: overwrite; temp file + `rename`; append-only log; SQLite modes; with `fsync` every update, every k
updates (periodic fsync), or never.

Measured on real Linux file systems (block-level power-loss snapshots, kernel defaults unless named):
overwrite **without fsync** left an **empty file** even on default ext4 at one update per second; rename
**without fsync** did so on XFS and on ext4 with `noauto_da_alloc` in every crash and on default ext4 in about one
crash in six; Btrfs produced none. On default ext4 at a slow rate (one update every ten seconds) neither failed, so
testing on one platform at one rate can hide both; designs without fsync otherwise lost the last seconds; SQLite rollback journal with
`synchronous=FULL` lost the last transaction (use EXTRA). See [[Example - Persisting a small record]].
