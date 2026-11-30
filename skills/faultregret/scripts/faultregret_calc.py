#!/usr/bin/env python3
"""FaultRegret calculator: price faults as regret and choose a mechanism. Standard library only.

    python faultregret_calc.py study.json            # Markdown report on stdout
    python faultregret_calc.py study.json --json     # machine-readable result

The spec (see ../assets/study-template.json):
  unit, materiality            the cost unit and the threshold below which regret is not worth acting on
  overhead_unit, kappa         overhead unit of the options and the price of one unit in `unit` (1 if already money)
  params                       named uncertain inputs, shared by every place that references them as "$name"
  options                      {id: {label, overhead}}
  fault_models                 [{name, faults (per period), outcomes: {option: [{class, p, cost}]}}]
  classical (optional)         {metric, flag, values: {model: {option: value}}}: the usual rule, higher = worse
Any number may be a scalar, [lo, hi] (uniform), {"lo", "mode", "hi"} (triangular) or "$param". Probabilities of
an option's outcome classes may sum to less than 1; the rest is "no effect".
"""
import json
import random
import sys


def _draw(v, params, rng):
    if isinstance(v, str) and v.startswith('$'):
        return params[v[1:]]
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, list) and len(v) == 2:
        return rng.uniform(float(v[0]), float(v[1]))
    if isinstance(v, dict) and {'lo', 'hi'} <= set(v):
        return rng.triangular(float(v['lo']), float(v['hi']), float(v.get('mode', (v['lo'] + v['hi']) / 2)))
    raise ValueError('cannot read number %r' % (v,))


def _bounds(v, spec_params):
    """(lo, mid, hi) of an input, for sensitivity."""
    if isinstance(v, str) and v.startswith('$'):
        return _bounds(spec_params[v[1:]], spec_params)
    if isinstance(v, (int, float)):
        return (float(v),) * 3
    if isinstance(v, list):
        return float(v[0]), (float(v[0]) + float(v[1])) / 2, float(v[1])
    return float(v['lo']), float(v.get('mode', (v['lo'] + v['hi']) / 2)), float(v['hi'])


def regret_once(spec, rng, fixed=None):
    """One joint draw of every input; returns {(model, option): regret}."""
    fixed = fixed or {}
    params = {k: fixed.get('$' + k, _draw(v, {}, rng)) for k, v in spec.get('params', {}).items()}
    out = {}
    for fm in spec['fault_models']:
        n = fixed.get('faults:' + fm['name'], _draw(fm['faults'], params, rng))
        for o in spec['options']:
            classes = fm['outcomes'].get(o, [])
            p_sum = 0.0
            exp = 0.0
            for c in classes:
                p = _draw(c['p'], params, rng)
                p_sum += p
                exp += p * _draw(c['cost'], params, rng)
            if p_sum > 1.0 + 1e-9:
                raise ValueError('outcome probabilities of %r under %r sum to %.3f > 1' % (o, fm['name'], p_sum))
            out[(fm['name'], o)] = n * exp
    return out


def _pct(xs, q):
    xs = sorted(xs)
    i = min(len(xs) - 1, max(0, int(round(q * (len(xs) - 1)))))
    return xs[i]


def _mean(xs):
    return sum(xs) / len(xs)


def analyse(spec, samples=None, seed=None):
    rng = random.Random(spec.get('seed', 1) if seed is None else seed)
    n = samples or spec.get('samples', 4000)
    draws = [regret_once(spec, rng) for _ in range(n)]
    opts, models = list(spec['options']), [fm['name'] for fm in spec['fault_models']]
    over = {o: float(spec['options'][o].get('overhead', 0.0)) for o in opts}
    kappa = spec.get('kappa')
    mu = float(spec['materiality'])
    cell = {(m, o): [d[(m, o)] for d in draws] for m in models for o in opts}
    mean = {k: _mean(v) for k, v in cell.items()}
    worst = {o: max(mean[(m, o)] for m in models) for o in opts}
    worst_model = {o: max(models, key=lambda m: mean[(m, o)]) for o in opts}
    safe = [o for o in opts if worst[o] <= mu]
    res = dict(unit=spec.get('unit', ''), materiality=mu, overhead_unit=spec.get('overhead_unit', ''), kappa=kappa,
               samples=n, table=[], safe=safe)
    for o in opts:
        row = dict(option=o, label=spec['options'][o].get('label', o), overhead=over[o], worst=worst[o],
                   worst_model=worst_model[o], cells={})
        for m in models:
            v = cell[(m, o)]
            row['cells'][m] = dict(mean=mean[(m, o)], lo=_pct(v, 0.05), hi=_pct(v, 0.95), material=mean[(m, o)] > mu)
        res['table'].append(row)
    # frontier on (worst-case regret, overhead) and break-even prices with 90% intervals
    items = [(o, worst[o], over[o]) for o in opts]
    front = [a for a in items if not any(b[1] <= a[1] and b[2] <= a[2] and (b[1] < a[1] or b[2] < a[2]) for b in items)]
    front.sort(key=lambda a: (a[2], a[1]))
    res['frontier'] = [a[0] for a in front]
    res['break_even'] = []
    for lo, hi in zip(front, front[1:]):
        dO = hi[2] - lo[2]
        if dO <= 0:
            continue
        per = [(max(d[(m, lo[0])] for m in models) - max(d[(m, hi[0])] for m in models)) / dO for d in draws]
        res['break_even'].append(dict(cheaper=lo[0], protective=hi[0], price=(lo[1] - hi[1]) / dO,
                                      lo=_pct(per, 0.05), hi=_pct(per, 0.95)))
    # the choice and the verdict
    if kappa is not None:
        choice = min(opts, key=lambda o: (worst[o] + kappa * over[o], over[o]))
    elif safe:
        choice = min(safe, key=lambda o: (over[o], worst[o]))
    else:
        choice = min(opts, key=lambda o: worst[o])
    res['choice'] = choice
    if not safe:
        verdict = ('No option keeps worst-case regret below %g %s. The least is %s (%.4g). A stronger mechanism is '
                   'probably not the fix: look at application-level controls (reconciliation, idempotency, alerts) '
                   'that limit how long a fault lasts.' % (mu, res['unit'], _lab(spec, choice), worst[choice]))
        trivial = False
    else:
        cheap = min(safe, key=lambda o: (over[o], worst[o]))
        span = max(over[o] for o in safe) - min(over[o] for o in safe)
        trivial = len(safe) > 1 and kappa is not None and kappa * span < mu
        parts = ['Safe options (worst-case regret below %g %s): %s.' % (mu, res['unit'], ', '.join(_lab(spec, o) for o in safe)),
                 'Choose %s.' % _lab(spec, choice)]
        if trivial:
            parts.append('At this price of overhead the differences among the safe options cost less than the threshold: '
                         'the choice among them is trivial, so pick the cheapest (%s) and move on.' % _lab(spec, cheap))
        elif kappa is None and len(safe) > 1:
            parts.append('The cheapest safe option is the default; to choose among safe options on more than overhead, '
                         'state the price of one unit of overhead (kappa) and its source.')
        verdict = ' '.join(parts)
    res['trivial'] = trivial
    res['verdict'] = verdict
    # the usual rule
    cl = spec.get('classical')
    if cl:
        res['classical'] = {}
        for m in models:
            vals = cl['values'].get(m, {})
            flagged = {o for o in opts if o in vals and vals[o] > cl['flag']}
            material = {o for o in opts if mean[(m, o)] > mu}
            tp = len(flagged & material)
            res['classical'][m] = dict(metric=cl['metric'], flag=cl['flag'],
                                       wrongly_rejected=sorted(flagged - material), wrongly_accepted=sorted(material - flagged),
                                       precision=(tp / len(flagged)) if flagged else None,
                                       recall=(tp / len(material)) if material else None)
    # sensitivity: set each uncertain input to its low and high end, the others at their midpoint
    res['sensitivity'] = sensitivity(spec, choice)
    return res


def _lab(spec, o):
    return spec['options'][o].get('label', o)


def _choice_with(spec, fixed):
    d = regret_once(spec, random.Random(0), fixed)
    models = [fm['name'] for fm in spec['fault_models']]
    opts = list(spec['options'])
    over = {o: float(spec['options'][o].get('overhead', 0.0)) for o in opts}
    worst = {o: max(d[(m, o)] for m in models) for o in opts}
    mu, kappa = float(spec['materiality']), spec.get('kappa')
    safe = [o for o in opts if worst[o] <= mu]
    if kappa is not None:
        return min(opts, key=lambda o: (worst[o] + kappa * over[o], over[o]))
    return min(safe, key=lambda o: (over[o], worst[o])) if safe else min(opts, key=lambda o: worst[o])


def sensitivity(spec, base_choice):
    inputs = {}
    for k, v in spec.get('params', {}).items():
        inputs['$' + k] = _bounds(v, spec.get('params', {}))
    for fm in spec['fault_models']:
        inputs['faults:' + fm['name']] = _bounds(fm['faults'], spec.get('params', {}))
    mids = {k: b[1] for k, b in inputs.items()}
    centre = _choice_with(_fix_rest(spec), mids)
    flips = []
    for k, (lo, mid, hi) in inputs.items():
        if lo == hi:
            continue
        for end, val in (('low', lo), ('high', hi)):
            f = dict(mids); f[k] = val
            c = _choice_with(_fix_rest(spec), f)
            if c != centre:
                flips.append(dict(input=k, end=end, value=val, choice=c))
    return dict(at_midpoints=centre, flips=flips)


def _fix_rest(spec):
    """Copy of the spec whose unnamed uncertain numbers are set to their midpoints (sensitivity varies named ones)."""
    def mid(v):
        if isinstance(v, list) and len(v) == 2:
            return (float(v[0]) + float(v[1])) / 2
        if isinstance(v, dict) and {'lo', 'hi'} <= set(v):
            return float(v.get('mode', (v['lo'] + v['hi']) / 2))
        return v
    s = json.loads(json.dumps(spec))
    for fm in s['fault_models']:
        for o, classes in fm['outcomes'].items():
            for c in classes:
                c['p'], c['cost'] = mid(c['p']), mid(c['cost'])
    return s


def markdown(spec, r):
    models = [fm['name'] for fm in spec['fault_models']]
    L = ['## FaultRegret: %s' % spec.get('decision', 'decision'), '',
         '**Verdict.** %s' % r['verdict'], '',
         'Regret per period in %s (mean, 90%% range from %d joint draws of the inputs); **bold** = material '
         '(above %g).' % (r['unit'], r['samples'], r['materiality']), '',
         '| Option | Overhead (%s) | %s | Worst case |' % (r['overhead_unit'] or 'units', ' | '.join(models)),
         '|---|---|' + '---|' * len(models) + '---|']
    for row in r['table']:
        cells = []
        for m in models:
            c = row['cells'][m]
            s = '%.4g (%.3g–%.3g)' % (c['mean'], c['lo'], c['hi'])
            cells.append('**%s**' % s if c['material'] else s)
        L.append('| %s | %g | %s | %.4g |' % (row['label'], row['overhead'], ' | '.join(cells), row['worst']))
    L += ['', '**Frontier** (worst-case regret vs overhead): ' + ' → '.join(_lab(spec, o) for o in r['frontier'])]
    for b in r['break_even']:
        L.append('- %s → %s: removes %.4g of regret per unit of overhead (90%% range %.3g to %.3g); worth it while one unit '
                 'of overhead is priced below that%s.'
                 % (_lab(spec, b['cheaper']), _lab(spec, b['protective']), b['price'], b['lo'], b['hi'],
                    '; the range includes zero, so the data do not support a price' if b['lo'] <= 0 <= b['hi'] else ''))
    if r.get('classical'):
        L += ['', '**Your usual rule** (%s above %g):' % (spec['classical']['metric'], spec['classical']['flag'])]
        for m, c in r['classical'].items():
            L.append('- %s: wrongly rejects %s; wrongly accepts %s.' % (
                m, ', '.join(_lab(spec, o) for o in c['wrongly_rejected']) or 'nothing',
                ', '.join(_lab(spec, o) for o in c['wrongly_accepted']) or 'nothing'))
    s = r['sensitivity']
    L += ['', '**Sensitivity.** With every uncertain input at its midpoint the choice is %s.' % _lab(spec, s['at_midpoints'])]
    if s['flips']:
        for f in s['flips']:
            L.append('- It changes to %s when %s is at its %s end (%g).' % (_lab(spec, f['choice']), f['input'], f['end'], f['value']))
    else:
        L.append('- No single input at either end of its range changes the choice.')
    return '\n'.join(L)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    spec = json.load(open(argv[1]))
    r = analyse(spec)
    if '--json' in argv:
        print(json.dumps(r, indent=1, default=str))
    else:
        print(markdown(spec, r))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
