---
tags: [faultregret, concept]
---
# Fault model

How faults reach the system: which faults, how often, and for each option what one fault does
([[Outcome classes]]).

- Prefer **measured** outcomes: fault injection on the platform you deploy to, incident history, vendor docs.
- Use **realistic** models; a pessimistic bound (e.g. "nothing is written back unless synced") is a bound, not a
  platform. See [[Robust choice]].
- Sweep the fault rate when unsure.
