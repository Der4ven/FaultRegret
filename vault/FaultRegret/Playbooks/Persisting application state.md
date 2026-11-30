---
tags: [faultregret, playbook]
---
# Persisting application state

Options: overwrite; temp file + `rename`; append-only log; SQLite modes; with `fsync` every update, every k
updates (periodic fsync), or never.

Measured on real Linux file systems (block-level power-loss snapshots, kernel defaults unless named):
overwrite **without fsync** left an **empty file** even on default ext4; rename **without fsync** was safe on
default ext4 but left an empty file on ext4 with `noauto_da_alloc` and on XFS, so testing on default ext4 alone
hides it; designs without fsync otherwise lost the last seconds; SQLite rollback journal with
`synchronous=FULL` lost the last transaction (use EXTRA). See [[Example - Persisting a small record]].
