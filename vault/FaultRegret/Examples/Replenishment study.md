---
tags: [faultregret, example]
---
# Replenishment study

The research behind FaultRegret: 19 persistence designs crashed under LazyFS's modelled semantics and on five real
Linux platforms, priced in a store replenishment advisor on 3,073 real Walmart (M5) seasons. Regret was bimodal: an
empty or reverted record cost up to $108 per item-season (up to eight times a normal season; still material if stock
is recounted on restart), a few lost seconds cost fractions of a cent. Crash consistency was an exact filter on the
real platforms but not under LazyFS's POSIX bound; data loss raised false alarms; among the 17 safe designs the
choice was trivial.
