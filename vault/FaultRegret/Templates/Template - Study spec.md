---
tags: [faultregret, template]
---
# Study spec

Input for the [[Calculator]]. Numbers may be scalars, `[lo, hi]` ranges, `{lo, mode, hi}` or `"$param"`.

```json
{
  "decision": "Retry policy for the payment API called at checkout",
  "unit": "USD per month",
  "materiality": 300,
  "overhead_unit": "USD per month",
  "kappa": 1.0,
  "params": {
    "margin": [4, 8],
    "decline_rate": [0.01, 0.05]
  },
  "options": {
    "none":    {"label": "No retry",                       "overhead": 0},
    "retry3":  {"label": "3 immediate retries",            "overhead": 0},
    "backoff": {"label": "3 retries, backoff 1-2-4 s",     "overhead": 0},
    "hedge":   {"label": "Hedged second request at 0.5 s", "overhead": 48},
    "defer":   {"label": "Backoff, then authorize later",  "overhead": 20}
  },
  "fault_models": [
    {
      "name": "blips (3 s, 30 a day)",
      "faults": [90, 150],
      "outcomes": {
        "none":    [{"class": "checkout fails", "p": 1.0,  "cost": "$margin"}],
        "retry3":  [{"class": "checkout fails", "p": 0.95, "cost": "$margin"}],
        "backoff": [{"class": "checkout fails", "p": [0.2, 0.35], "cost": "$margin"}],
        "hedge":   [{"class": "checkout fails", "p": 0.85, "cost": "$margin"}],
        "defer":   [{"class": "deferred, later declined", "p": [0.005, 0.0175], "cost": 24}]
      }
    },
    {
      "name": "incidents (1 min, 2 a day)",
      "faults": [120, 220],
      "outcomes": {
        "none":    [{"class": "checkout fails", "p": 1.0,  "cost": "$margin"}],
        "retry3":  [{"class": "checkout fails", "p": 1.0,  "cost": "$margin"}],
        "backoff": [{"class": "checkout fails", "p": 0.94, "cost": "$margin"}],
        "hedge":   [{"class": "checkout fails", "p": 0.99, "cost": "$margin"}],
        "defer":   [{"class": "deferred, later declined", "p": [0.01, 0.047], "cost": 24}]
      }
    }
  ],
  "classical": {
    "metric": "failed checkouts per month",
    "flag": 150,
    "values": {
      "blips (3 s, 30 a day)":      {"none": 120, "retry3": 114, "backoff": 33, "hedge": 102, "defer": 0},
      "incidents (1 min, 2 a day)": {"none": 170, "retry3": 170, "backoff": 160, "hedge": 168, "defer": 0}
    }
  },
  "samples": 4000,
  "seed": 1
}
```
