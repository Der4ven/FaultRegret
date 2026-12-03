---
tags: [faultregret, playbook]
---
# Persisting application state

Options: overwrite; temp file + `rename`; append-only log; SQLite modes; with `fsync` every update, every k
updates (periodic fsync), or never.

What platforms do on power loss differs by file system, mount options and update rate. Overwriting in place
**without fsync** can leave an **empty file**. A temp file + rename **without fsync** can too, on file systems that do
not force the data out before the rename (XFS, ext4 with `noauto_da_alloc`); default ext4's `auto_da_alloc` narrows
that window but does not close it. A record updated rarely may come through every test, so testing on one platform
at one rate can hide the risk. Designs without fsync otherwise lose the last seconds. SQLite's rollback journal with
`synchronous=FULL` can lose the last committed transaction, as SQLite documents (use EXTRA). See
[[Example - Persisting a small record]].
