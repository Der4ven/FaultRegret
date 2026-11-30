---
tags: [faultregret, example]
---
# Backup frequency

Startup Postgres, two restore events a year. Hourly snapshots and PITR are both safe and the choice between them is
trivial; an "RPO of 5 minutes" rule picks PITR, harmless over-engineering here. Playbook:
[[Backups and point-in-time recovery]].
