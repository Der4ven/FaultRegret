"""faultregret - command-line interface of FaultRegret Lab, a decision-support framework for choosing
fault-tolerance mechanisms.

  Evaluation (on a Linux machine or VM, as root): the  fr  command (fr setup | eval | e2e | report | live)

  Dialogue (what a builder acts on)
  faultregret decide storage [--view real|lazyfs] [--kappa K] [--restart config|recount]
                                          Study 1: robust choice of persistence design, break-even price,
                                          and whether crash consistency or data loss would mislead
  faultregret decide network [--penalty 3|10|30]
                                          Study 2: transport faults ranked by regret, classical agreement
  faultregret explain DESIGN MODEL        incident analysis: Shapley attribution of a bad season to its crashes

  Data (fault injection on Linux)
  faultregret crash DESIGN MODEL          one live power loss with LazyFS; MODEL = posix | wb2 | wb10 | wb50
  faultregret campaign OUT [--trials N]   full crash campaign over 19 designs x 4 persistence models

  Model (adapters and the fixed core)

  faultregret validate ADAPTER            check the adapter contract and applicability
  faultregret run ADAPTER [-o OUT]        paired runs, regret and companion measures -> results JSON
  faultregret report RESULTS              summary table: crash outcome, overhead, regret, tau
  faultregret select RESULTS --kappa K    cost-optimal design for an overhead price (or --budget B)
"""
import argparse
import json
import random
import sys

from . import adapter as A
from . import select as S


def cmd_validate(args):
    a = A.load(args.adapter)
    print('OK  %s' % a.get('name'))
    for s in A.SLOTS:
        print('  %-11s %s' % (s, a['contract'][s]))
    return 0


def cmd_run(args):
    from .engine import run
    a = A.load(args.adapter)
    print('FaultRegret: %s' % a.get('name'))
    R = run(a, sweeps=not args.quick, phases=not args.quick)
    out = args.out or 'results.json'
    json.dump(R, open(out, 'w'), indent=1)
    print('wrote %s  (fault-free season cost %.0f, %d episodes, %.1f s)' % (out, R['clean_cost'], R['episodes'], R['runtime_s']))
    return 0


def _fmt_outcome(c):
    if c['p_total_loss'] > 0:
        return '%3.0f%% total loss' % (100 * c['p_total_loss'])
    if c['mean_lost_when_valid']:
        return '%.1f updates lost' % c['mean_lost_when_valid']
    return 'nothing lost'


def cmd_report(args):
    R = json.load(open(args.results))
    print('%s   fault-free season cost %.0f' % (R['adapter'], R['clean_cost']))
    for model in R['models']:
        print('\n== %s model' % model)
        print('  %-28s %-18s %9s %10s %9s %8s' % ('design', 'after a crash', 'median us', 'O (s/seas)', 'dR', 'CVaR'))
        for did, d in R['designs'][model].items():
            print('  %-28s %-18s %9.1f %10.3f %9.0f %8.0f' % (d['name'], _fmt_outcome(d['classical']), d['overhead']['median_us'],
                                                         d['overhead']['O'], d['dR'], d['cvar']))
        m = R['measures'][model]
        print('  Kendall tau vs updates lost %.2f | vs consistency %.2f' % (m['tau_updates_lost'], m['tau_consistency']))
        if m['consistent_but_costly']:
            print('  consistent but costly: %s' % ', '.join(m['consistent_but_costly']))
        sel = R['selection'][model]
        print('  frontier: %s' % ' -> '.join(sel['frontier']))
        for b in sel['break_even']:
            print('  break-even: %s worth it over %s when overhead costs less than %.0f per %s'
                  % (b['protective'], b['cheaper'], b['price'], 'second'))
    return 0


def cmd_select(args):
    R = json.load(open(args.results))
    for model in R['models']:
        ds = R['designs'][model]
        items = [dict(name=k, dR=v['dR'], O=v['overhead']['O']) for k, v in ds.items()]
        res = S.select(items, kappa=args.kappa, budget=args.budget)
        print('== %s' % model)
        print('  dominated: %s' % ', '.join(res['dominated']))
        for b in res['break_even']:
            print('  %s -> %s at kappa = %.1f' % (b['cheaper'], b['protective'], b['price']))
        if 'best_for_price' in res:
            b = res['best_for_price']
            print('  kappa = %g: choose %s (J = %.1f)' % (b['kappa'], b['design'], b['J']))
        if 'best_within_budget' in res:
            b = res['best_within_budget']
            print('  budget = %g: choose %s' % (b['budget'], b['design']))
    return 0


def cmd_crash(args):
    from .injectors.lazyfs import LazyFS, crash_once2
    fs = LazyFS(args.mount, args.fifo)
    if not fs.available():
        print('LazyFS is not mounted at %s. On macOS run inside the Docker image (see README).' % args.mount)
        return 2
    row = crash_once2(fs, args.design, args.model, random.Random(args.seed), k=random.randint(1, 10 ** 6))
    if args.json:
        print(json.dumps(row)); return 0
    if row['status'] != 'ok' or row['recovered'] == 0 and not row['rolled_back_to_start']:
        what = 'NO USABLE STATE (%s)' % row['status']
    elif row['rolled_back_to_start']:
        what = 'valid, but back to the installation state (all %d updates lost)' % row['acked']
    elif row['lost']:
        what = 'valid, %d recent update(s) lost' % row['lost']
    else:
        what = 'valid, nothing lost'
    print('%-16s %-6s power loss after update %d of 220 -> %s' % (args.design, args.model, row['acked'], what))
    return 0


def cmd_campaign(args):
    from .injectors.lazyfs import campaign2
    campaign2(args.mount, args.out, trials=args.trials, fifo=args.fifo)
    return 0


def cmd_explain(args):
    from .domains import retail_real as R
    from .explain import explain, worst_episode
    W = R.load(args.data)
    rows = [r for r in json.load(open(args.crashes)) if r['design'] == args.design and r['model'] == args.model]
    F = R.Faults(rows)
    ep = args.episode if args.episode is not None else worst_episode(W, F, model=args.decision)[0]
    res = explain(W, F, ep, model=args.decision)
    print('Incident analysis: %s in store %s, season from %s' % (res['item'], res['store'], res['start']))
    print('  fault-free cost $%.2f, regret $%.2f, interaction $%.2f' % (res['clean_cost'], res['regret'], res['interaction']))
    for c in res['crashes']:
        print('  day %3d %-9s %-18s Shapley $%7.2f  alone $%7.2f' % (c['day'], c['phase'], c['outcome'], c['shapley'], c['alone']))
    if args.out:
        json.dump(res, open(args.out, 'w'), indent=1)
    return 0


def cmd_decide(args):
    from . import decide as D
    if args.study == 'storage':
        D.print_storage(D.decide_storage(view=args.view, kappa=args.kappa, restart=args.restart, decision=args.decision))
    else:
        D.print_network(D.decide_network(penalty='%.1f' % args.penalty))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog='faultregret', description='FaultRegret Lab: decision support for choosing fault-tolerance mechanisms.')
    sp = p.add_subparsers(dest='cmd', required=True)
    v = sp.add_parser('validate'); v.add_argument('adapter'); v.set_defaults(f=cmd_validate)
    r = sp.add_parser('run'); r.add_argument('adapter'); r.add_argument('-o', '--out'); r.add_argument('--quick', action='store_true',
                                                                                                   help='skip phase and sweep runs')
    r.set_defaults(f=cmd_run)
    rp = sp.add_parser('report'); rp.add_argument('results'); rp.set_defaults(f=cmd_report)
    s = sp.add_parser('select'); s.add_argument('results'); s.add_argument('--kappa', type=float); s.add_argument('--budget', type=float)
    s.set_defaults(f=cmd_select)
    c = sp.add_parser('crash'); c.add_argument('design'); c.add_argument('model', choices=['posix', 'wb2', 'wb10', 'wb50'])
    c.add_argument('--mount', default='/tmp/lfs.mnt'); c.add_argument('--fifo', default='/tmp/faults.fifo'); c.add_argument('--seed', type=int)
    c.add_argument('--json', action='store_true', help='print the raw outcome record')
    c.set_defaults(f=cmd_crash)
    cg = sp.add_parser('campaign'); cg.add_argument('out'); cg.add_argument('--trials', type=int, default=80)
    cg.add_argument('--mount', default='/tmp/lfs.mnt'); cg.add_argument('--fifo', default='/tmp/faults.fifo'); cg.set_defaults(f=cmd_campaign)
    x = sp.add_parser('explain'); x.add_argument('design'); x.add_argument('model')
    x.add_argument('--data', default='data/m5_episodes_v2.npz'); x.add_argument('--crashes', default='data/crash_v2.json')
    x.add_argument('--episode', type=int); x.add_argument('--decision', default='ses'); x.add_argument('-o', '--out')
    x.set_defaults(f=cmd_explain)
    dc = sp.add_parser('decide', help='decision support: robust choice, break-even price, classical agreement')
    dc.add_argument('study', choices=['storage', 'network']); dc.add_argument('--kappa', type=float, help='price of overhead, $ per second of persist time')
    dc.add_argument('--decision', default='ses', choices=['ses']); dc.add_argument('--view', default='real', choices=['real', 'lazyfs']); dc.add_argument('--restart', default='config', choices=['config', 'recount'])
    dc.add_argument('--penalty', type=float, default=10.0, choices=[3.0, 10.0, 30.0]); dc.set_defaults(f=cmd_decide)
    args = p.parse_args(argv)
    return args.f(args)


if __name__ == '__main__':
    sys.exit(main())
