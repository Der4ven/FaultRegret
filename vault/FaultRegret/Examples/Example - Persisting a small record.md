---
tags: [faultregret, example]
---
# Persisting a small record

A record every event updates. The expensive outcome is an empty or silently old record, not a few lost updates.
Avoid rename/overwrite without fsync on platforms without the ext4 heuristic; among the remaining designs the choice
is often trivial unless overhead is priced. Playbook: [[Persisting application state]]. Research: [[Replenishment study]].
