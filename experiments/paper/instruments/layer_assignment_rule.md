# Layer assignment rule (F1-F5)

A fault is assigned to exactly one layer by walking the data path **from the event to the decision** and stopping
at the **first data-quality property that is violated** (Wang and Strong). Ask the questions in order; the first
"yes" decides the layer.

| Order | Question | Property | Layer |
|---|---|---|---|
| 1 | Is data that the system had acknowledged as stored no longer present, or present only in an older version, after the fault? | durability | F1 Storage |
| 2 | Is the data present and correct but older than the decision assumes (late arrival, delayed update, stale cache or snapshot)? | timeliness | F2 Freshness |
| 3 | Could the data not be reached at all within the decision deadline (lost message, partition, unreachable service)? | accessibility | F3 Network |
| 4 | Do two copies or views of the same data disagree at decision time (replica divergence, split brain, read from a lagging replica that is itself current)? | consistency | F4 Replication |
| 5 | Is the data present, current, reachable and agreed, but wrong (duplicated, corrupted, malformed, mis-attributed)? | believability | F5 Integrity |

Tie-breaks
- A replica that is behind the primary: F4 if another copy is read concurrently and disagrees; F2 if the system
  reads only the lagging copy and it is merely old.
- A lost message that is retried and arrives late: F2 (it arrives); a lost message that never arrives: F3.
- A torn or partially persisted write that leaves unparseable data: F1 (durability of the acknowledged write fails
  first); if it leaves parseable but wrong data: F5.

Reliability check: two coders independently apply the rule to the same faults (the fault descriptions in the field
studies and the fault configurations of the experiments); agreement is reported as Cohen's kappa. Disagreements are
discussed and the rule is revised if a question is ambiguous.

Coding sheet: `layer_coding_sheet.csv` (one row per fault: id, source, description, coder, layer, question that decided).
