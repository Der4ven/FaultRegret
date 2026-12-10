"""Cost-optimal mitigation selection: J(m) = dR(m) + kappa * O(m).

Given designs with regret dR and overhead O (both per season), the module
  - removes dominated designs (another design has <= regret and <= overhead, one strictly),
  - computes break-even prices of overhead between neighbours on the frontier,
  - returns the design of least total cost for a price kappa, or of least regret within a budget B.
"""


def frontier(items):
    """items: list of dict(name, dR, O). Returns the non-dominated designs sorted by overhead."""
    keep = []
    for a in items:
        dominated = any((b['dR'] <= a['dR'] and b['O'] <= a['O']) and (b['dR'] < a['dR'] or b['O'] < a['O'])
                        for b in items if b is not a)
        if not dominated:
            keep.append(a)
    # among exact ties keep one
    seen, out = set(), []
    for a in sorted(keep, key=lambda d: (d['O'], d['dR'])):
        k = (round(a['O'], 12), round(a['dR'], 9))
        if k not in seen:
            seen.add(k); out.append(a)
    return out


def break_even(front):
    """Price of overhead at which each more protective neighbour becomes worth it.
    Returns list of dict(cheaper, protective, price)."""
    out = []
    for lo, hi in zip(front, front[1:]):
        dO = hi['O'] - lo['O']
        price = (lo['dR'] - hi['dR']) / dO if dO > 0 else float('inf')
        out.append(dict(cheaper=lo['name'], protective=hi['name'], price=price))
    return out


def total_cost(item, kappa):
    return item['dR'] + kappa * item['O']


def best_for_price(items, kappa):
    return min(items, key=lambda d: (total_cost(d, kappa), d['O']))


def best_within_budget(items, budget):
    ok = [d for d in items if d['O'] <= budget]
    return min(ok, key=lambda d: (d['dR'], d['O'])) if ok else None


def select(items, kappa=None, budget=None):
    front = frontier(items)
    res = dict(frontier=[d['name'] for d in front], dominated=[d['name'] for d in items if d not in front],
               break_even=break_even(front))
    if kappa is not None:
        b = best_for_price(items, kappa)
        res['best_for_price'] = dict(kappa=kappa, design=b['name'], J=total_cost(b, kappa))
    if budget is not None:
        b = best_within_budget(items, budget)
        res['best_within_budget'] = dict(budget=budget, design=b['name'] if b else None)
    return res
