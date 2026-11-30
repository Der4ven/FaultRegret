# Paper-and-pencil worksheet

A first estimate of the same decision, without code. It ignores interactions between faults and the workload, so
use it to see whether a full study is worth running, not instead of one.

## Fill in, per mechanism and fault model

| | Mechanism A | Mechanism B | Mechanism C |
|---|---|---|---|
| Faults per period (f) | | | |
| Outcome classes after one fault (for example: nothing lost / recent work lost / state unusable) | | | |
| Probability of each class (p₁, p₂, p₃) | | | |
| Cost of each class to your system (c₁, c₂, c₃), including recovery | | | |
| **Regret per period** = f × Σ pᵢ cᵢ | | | |
| Overhead per period (O), in one unit | | | |

Then:

1. **Materiality.** Write down, before computing, the regret per period below which you would not act (m).
2. **Safe set.** Mechanisms with regret ≤ m.
3. **Choice.** The safe mechanism with the least overhead. If no mechanism is safe, the problem is not the
   mechanism: look for an application-level control that limits how long a fault's effect lasts.
4. **Price check.** If a safer mechanism costs ΔO more overhead and saves ΔR regret, it is worth it only if one unit
   of overhead costs less than ΔR / ΔO. If ΔR is smaller than m, the choice is trivial: take the cheaper one.
5. **Your usual measure.** Would your usual rule (for example "never lose an update" or "99.9% available") have
   chosen the same mechanism? If not, which way did it err: paying for protection you do not need, or accepting a
   mechanism whose faults are costly?

## Worked example: retry policy

A checkout service calls a payment API that has about 30 short blips a day (about 3 s each). A checkout whose
payment fails loses its margin, about $6.

| | No retry | 3 retries with backoff (1, 2, 4 s) | Backoff, then accept and authorize later |
|---|---|---|---|
| Checkouts hitting a blip per day | ≈ 4 | ≈ 4 | ≈ 4 |
| Share of those that still fail | 100% | ≈ 26% (the blip outlasts the last retry, at 4 s) | ≈ 26% deferred, of which 3% are declined later |
| Cost per failure | $6 margin | $6 margin | $24 basket value, for declined ones only |
| **Regret per day** | ≈ $24 | ≈ $6–8 | ≈ $1 |
| Overhead | none | a few extra calls during blips | a few extra calls; some deferred risk |

With m = $10 a day, the backoff policies are safe and no retry is not. The code version of this example
(`examples/retry_policy`) gives $23.6, $8.1 and $1.2, and adds a second fault model (minute-long incidents) under
which only deferral stays safe.
