# Concepts and where they come from

**Regret.** For a mechanism m, a fault model F and a scenario w, regret is C(w, m, F) − C(w, ∅), the cost of the
scenario with faults minus the cost of the same scenario without faults (the *fault-free twin*), averaged over
scenarios. The word is used in its counterfactual sense, the cost relative to what would have happened without the
fault. It is not regret against the best action in hindsight as in decision theory or online learning, and it can
be negative. The quantity belongs to the performability tradition (Meyer, 1980), which evaluates a degradable system
by the value of what it accomplishes rather than by whether it is up.

**Common random numbers.** Paired runs share every random draw except the mechanism and the faults, so differences
between mechanisms are measured without the workload's noise. Named streams make this robust to code that branches
on the mechanism.

**Materiality.** A threshold below which regret is not worth acting on, fixed before the results are seen.

**Selection rule.** Total cost J(m) = R(m) + κ·O(m), where O is overhead in one unit and κ the price of one unit.
Mechanisms beaten on both R and O are dominated; between neighbours on the remaining frontier, the break-even price
ΔR/ΔO says when the more protective one pays off. This is the incremental cost-effectiveness ratio of health
economics applied to fault tolerance. Over several fault models, the robust view takes each mechanism's worst case
(minimax), which is only as meaningful as the set of models: include platforms that exist.

**Triviality.** When the overhead differences among mechanisms with immaterial regret cost less than the threshold at
the stated κ, the choice among them does not matter; FaultRegret says so instead of producing a break-even price
for a decision that does not need one.

**Classical measures as filters.** A builder rarely ranks mechanisms; they reject those that fail a threshold on
some measure. FaultRegret therefore checks a classical measure by its precision and recall as a filter for
material regret. Rank agreement (Kendall's tau-b) is reported too, with the share of tied regret pairs, because rank
statistics are uninformative when most mechanisms tie near zero.

**Intervals.** Bias-corrected and accelerated (BCa) bootstrap over scenarios, and optionally a two-level bootstrap
that also resamples measured fault outcomes.

## Decision-support lineage

FaultRegret is organized as a decision-support system in the classic sense (Sprague, 1980): a data component (the
scenarios and measured fault outcomes), a model component (your system's cost function and the selection rule) and
a dialogue component (the report, the verdict and the classical check). It supports a semi-structured decision
(Gorry and Scott Morton, 1971): the computation is structured, the choice of fault models, materiality and the price
of overhead are judgements that stay with you.

## References

- J. F. Meyer. On evaluating the performability of degradable computing systems. *IEEE Transactions on Computers*,
  C-29(8):720–731, 1980.
- R. H. Sprague. A framework for the development of decision support systems. *MIS Quarterly*, 4(4):1–26, 1980.
- G. A. Gorry and M. S. Scott Morton. A framework for management information systems. *Sloan Management Review*,
  13(1):55–70, 1971.
- B. Efron. Better bootstrap confidence intervals. *Journal of the American Statistical Association*,
  82(397):171–185, 1987.
