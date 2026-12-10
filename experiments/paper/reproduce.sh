#!/bin/bash
# Rebuild every table and figure of the paper from the stored campaign data.
#   experiments/paper/reproduce.sh          analysis only (minutes, any machine with Python)
#   experiments/paper/reproduce.sh --full   also rerun the experiments (hours; Linux with LazyFS, see README)
set -e
cd "$(dirname "$0")"
if [ "$1" = "--full" ]; then
  echo "[1/4] crash campaign (19 designs x 4 persistence models)"; python3 -c "from faultregret.injectors.lazyfs import campaign2; campaign2('/tmp/lfs.mnt', '../../data/crash_v2.json', trials=160)"
  echo "[2/4] torn writes";                         python3 run_torn.py
  echo "[3/4] end-to-end validation (development and held-out)"
  python3 run_e4.py posix,wb10 e4_results.json ../../data/crash_v2.json
  EPSEED=8 SEEDBASE=5000 python3 run_e4.py posix,wb10 e4_heldout.json ../../data/crash_v2.json
  echo "[4/4] network stack (Study 2)";           python3 run_e5.py
fi
echo "pricing crash outcomes (Study 1, two-level bootstrap)"; python3 analyze_e3.py 50
echo "selection, materiality, hypotheses";                  python3 report_e3.py > report.txt
echo "rank-agreement intervals (Table 5)";                  python3 tau_boot2.py > tau_table.txt
echo "restart-rule sensitivity";                            python3 restart_sens.py
echo "figures";                                              python3 make_figures.py
echo "done: report.txt, tau_table.txt, figures/"
