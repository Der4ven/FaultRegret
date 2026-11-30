"""Rerun the crash campaigns behind data/ (Linux, root; LazyFS mounted for the modelled semantics).

    python run_crashes.py lazyfs  /tmp/lfs.mnt          # 19 designs x 4 semantics x 160 crashes
    python run_crashes.py real                          # 19 designs x 5 platforms x 12 crashes at 1 update/s
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from faultregret.mechanisms.storage import DESIGNS

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.argv[1] == 'lazyfs':
    from faultregret.injectors.lazyfs import campaign
    campaign(sys.argv[2], os.path.join(HERE, 'data', 'lazyfs_outcomes.json'), trials=160)
else:
    from faultregret.injectors.blockcrash import campaign, template
    for p in ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']:
        campaign(os.path.join(HERE, 'data', 'platform_outcomes.json'), DESIGNS, [1.0], trials=12, platform=p,
                 work='/mnt/rl/frcrash')
