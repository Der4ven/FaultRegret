"""`fr`: FaultRegret evaluated the way the reference paper evaluated its library: used by a real application,
on real machines, against the rules developers use today, over varied conditions, with replications.

    fr setup      the experimental setup and whether this machine can run it
    fr decide     FaultRegret run now on the paper's raw crash evidence: the decision and why
                  (--kappa 1  to price persist time higher; --fs xfs  for one file system)
    fr eval       Experiment 1: what each rule chooses, fresh power losses and persist time measured here,
                  cost on held-out seasons, FaultRegret's improvement over each rule (resumable; ~45 min)
    fr e2e        Experiment 2: the real application through whole seasons and real crash outcomes
    fr report     all results: setup, tables, figure, end-to-end agreement
    fr live       in class: four fresh power losses at once, priced and set beside the table (~2 min)
    fr banner     the title shown at login

Results are kept in /var/lib/faultregret/eval, outside the Lab folder.
"""
import argparse
import shutil
import sys

_ART = {'wide_fault': ['███████╗ █████╗ ██╗   ██╗██╗  ████████╗', '██╔════╝██╔══██╗██║   ██║██║  ╚══██╔══╝', '█████╗  ███████║██║   ██║██║     ██║', '██╔══╝  ██╔══██║██║   ██║██║     ██║', '██║     ██║  ██║╚██████╔╝███████╗██║', '╚═╝     ╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝'], 'wide_regret': ['██████╗ ███████╗ ██████╗ ██████╗ ███████╗████████╗', '██╔══██╗██╔════╝██╔════╝ ██╔══██╗██╔════╝╚══██╔══╝', '██████╔╝█████╗  ██║  ███╗██████╔╝█████╗     ██║', '██╔══██╗██╔══╝  ██║   ██║██╔══██╗██╔══╝     ██║', '██║  ██║███████╗╚██████╔╝██║  ██║███████╗   ██║', '╚═╝  ╚═╝╚══════╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝   ╚═╝'], 'stack_fault': ['███████╗ █████╗ ██╗   ██╗██╗  ████████╗', '██╔════╝██╔══██╗██║   ██║██║  ╚══██╔══╝', '█████╗  ███████║██║   ██║██║     ██║', '██╔══╝  ██╔══██║██║   ██║██║     ██║', '██║     ██║  ██║╚██████╔╝███████╗██║', '╚═╝     ╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝'], 'stack_regret': ['██████╗ ███████╗ ██████╗ ██████╗ ███████╗████████╗', '██╔══██╗██╔════╝██╔════╝ ██╔══██╗██╔════╝╚══██╔══╝', '██████╔╝█████╗  ██║  ███╗██████╔╝█████╗     ██║', '██╔══██╗██╔══╝  ██║   ██║██╔══██╗██╔══╝     ██║', '██║  ██║███████╗╚██████╔╝██║  ██║███████╗   ██║', '╚═╝  ╚═╝╚══════╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝   ╚═╝'], 'ascii_fault': [' ______          _ _', '|  ____|        | | |', '| |__ __ _ _   _| | |_', '|  __/ _` | | | | | __|', '| | | (_| | |_| | | |_', '|_|  \\__,_|\\__,_|_|\\__|'], 'ascii_regret': [' _____                     _', '|  __ \\                   | |', '| |__) |___  __ _ _ __ ___| |_', "|  _  // _ \\/ _` | '__/ _ \\ __|", '| | \\ \\  __/ (_| | | |  __/ |_', '|_|  \\_\\___|\\__, |_|  \\___|\\__|', '             __/ |', '            |___/']}


def banner(force_color=False, width=None, login=False):
    """A large FaultRegret title: one line on wide terminals, FAULT over REGRET on 80 columns, plain ASCII if the
    terminal cannot show block characters."""
    color = force_color or sys.stdout.isatty()
    w1 = w2 = '\033[1;37m' if color else ''           # the whole title in bright white
    w3 = ''
    end = '\033[0m' if color else ''
    cols = width or shutil.get_terminal_size((80, 24)).columns
    enc = (getattr(sys.stdout, 'encoding', '') or '').lower()
    if 'utf' not in enc:
        f, r = _ART['ascii_fault'], _ART['ascii_regret']
        n = max(len(f), len(r)); f = f + [''] * (n - len(f)); wf = max(len(x) for x in _ART['ascii_fault'])
        lines = [w1 + a.ljust(wf) + ' ' + end + w2 + b + end for a, b in zip(f, r + [''] * (n - len(r)))]
    elif cols >= 92:
        wf = max(len(x) for x in _ART['wide_fault'])
        lines = [w1 + a.ljust(wf) + end + w2 + b + end for a, b in zip(_ART['wide_fault'], _ART['wide_regret'])]
    else:
        lines = [w1 + a + end for a in _ART['stack_fault']] + [w2 + b + end for b in _ART['stack_regret']]
    print()
    for l in lines:
        print('  ' + l)
    print('  ' + w3 + 'a real power cut on a real file system, priced on the paper\'s data' + end)
    print(flush=True)


def main(argv=None):
    import os
    os.environ.setdefault('NO_COLOR', '1')            # plain help and errors (Python 3.14 colours argparse)
    from . import evaluation as E
    ap = argparse.ArgumentParser(prog='fr', description='FaultRegret evaluation: FaultRegret against the rules developers '
                                 'use today, on real file systems and real Walmart seasons.')
    sp = ap.add_subparsers(dest='cmd')
    sp.add_parser('setup', help='the experimental setup, and whether this machine can run it')
    p = sp.add_parser('decide', help="run FaultRegret now on the paper's raw evidence: the decision and why")
    p.add_argument('--kappa', type=float, default=0.115, help='price of persist time, $ per second (default 0.115)')
    p.add_argument('--fs', choices=['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs'], action='append',
                   help='decide for this file system only (repeatable; default: all five)')
    p = sp.add_parser('eval', help='Experiment 1: rules vs FaultRegret (fresh crashes, held-out seasons)')
    p.add_argument('--reps', type=int, default=5, help='fresh power losses per design and file system (default 5)')
    p.add_argument('--parallel', type=int, help='crashes at a time (default: CPUs, up to 4)')
    p = sp.add_parser('e2e', help='Experiment 2: the real application through whole seasons')
    p.add_argument('--seasons', type=int, default=6, help='held-out seasons per design and file system (default 6)')
    sp.add_parser('report', help='all results')
    sp.add_parser('live', help='in class: four fresh power losses at once (about 2 minutes)')
    p = sp.add_parser('banner', help='the FaultRegret title'); p.add_argument('--color', action='store_true')
    p.add_argument('--login', action='store_true', help=argparse.SUPPRESS)
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if a.cmd is None:
        ap.print_help(); return
    if a.cmd == 'banner':
        return banner(force_color=a.color, login=a.login)
    if a.cmd == 'setup':
        for l in E.setup_lines():
            print(l)
        issues = E.environment()
        print('\nCHECK\n  machine        ' + ('ready' if not issues else 'NOT ready: ' + '; '.join(issues)))
        return
    if a.cmd == 'decide':
        E.decide_live(kappa=a.kappa, fss=a.fs)
        return
    if a.cmd == 'report':
        for l in E.report_lines():
            print(l)
        return
    issues = E.environment()
    if issues:
        raise SystemExit('this machine cannot run real power losses: ' + '; '.join(issues))
    if a.cmd == 'eval':
        print('EXPERIMENT 1: WHAT EACH RULE CHOOSES, AND WHAT THAT COSTS\n')
        print('1. The choices, from the paper\'s evidence')
        for l in E.decision_lines(E.decisions()):
            print(l)
        print('\n2. Measurements on this machine')
        E.measure(reps=a.reps, parallel=a.parallel)
        print('\n3. Pricing on the held-out seasons')
        E.evaluate()
        print('   done: see  fr report')
    elif a.cmd == 'e2e':
        print('EXPERIMENT 2: THE REAL APPLICATION THROUGH WHOLE SEASONS\n')
        E.e2e(seasons=a.seasons)
        print('\n  comparing with the pricing of the same seasons')
        E.e2e_compare()
        print('  done: see  fr report')
    elif a.cmd == 'live':
        E.live_sample()


if __name__ == '__main__':
    main()
