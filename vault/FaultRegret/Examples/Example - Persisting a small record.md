---
tags: [faultregret, example]
---
# Persisting a small record

A record every event updates. The expensive outcome is an empty or silently old record, not a few lost updates.
Avoid overwrite in place and rename without fsync; among the remaining designs the choice is often trivial unless
overhead is priced (flash wear, latency on a hot path). Playbook: [[Persisting application state]].
