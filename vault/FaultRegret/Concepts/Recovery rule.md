---
tags: [faultregret, concept]
---
# Recovery rule

What the system and team do after a fault: restart from defaults, replay a log, reconcile against a source of
truth, page a human. It often decides most of the cost. Treat it as an assumption and vary it in
[[Sensitivity analysis]]. A good recovery rule can turn an expensive outcome into a cheap one: an application that
reconciles its record against a source of truth on restart pays far less for an unusable record than one that
acts on it.
