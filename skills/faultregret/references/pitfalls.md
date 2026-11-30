# Pitfalls

Check each before giving a verdict.

1. **"Consistent" is not "fine".** A store that always recovers a valid state can still recover an old one. Ask
   how old the recovered state can be and what acting on it costs.
2. **"Lost data" is not "lost money".** Count what the lost data changes downstream. Data that the next
   reconciliation re-derives may cost nothing.
3. **A worst case over a model nobody runs.** A robust (minimax) choice is driven by the worst fault model in the
   set. If that model is a pessimistic bound rather than a real platform or a real bad month, report it separately
   and choose over the realistic models.
4. **An overhead price with no source.** If kappa cannot be traced to a bill, a contract, a conversion study or a
   device spec, do not present a break-even price as a finding. The triviality check often makes it unnecessary.
5. **A break-even price built on noise.** If the regret difference behind it is within the uncertainty, the
   price is not supported. Report the interval.
6. **Moving the threshold after seeing results.** Fix materiality first; if it must change, report both.
7. **Rank correlations over options that mostly tie.** When most options have near-zero regret, rank agreement
   between a metric and regret says nothing. Judge a metric as the user would use it: as a filter with a
   threshold.
8. **Ignoring recovery and repeated faults.** Two faults close together can cost more than twice one. Periodic
   syncs counted from process start, for example, make no durable progress if the process keeps crashing before
   reaching k updates and nothing else writes the data back.
9. **Mislabelled mechanisms.** "Group commit" acknowledges a write only after its batch is durable; syncing every k
   writes after acknowledging them is periodic `fsync`, which can lose up to k-1 acknowledged writes.
10. **Unmodelled failure modes.** `fsync` itself can fail (and on Linux, retrying it after an error does not make
    the data durable); disks can lie about flushes; replicas can diverge. Name what was not modelled.
11. **False precision.** Show ranges. Say which single number would flip the decision and how to measure it.
