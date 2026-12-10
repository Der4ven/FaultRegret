"""Crash campaign on four more real platforms (kernel defaults unless named), 19 designs, 1 update per second."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from faultregret.injectors.designs2 import DESIGNS
from faultregret.injectors.ext4crash import campaign, template, PLATFORMS
out = os.path.join(os.path.dirname(__file__), 'platform_results.json')
work = '/mnt/rl/pfwork'
os.makedirs(work, exist_ok=True)
for p in ['ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']:
    template(os.path.join(work, 'template-%s.img' % p), p)
for p in ['ext4-noautoalloc', 'xfs', 'btrfs', 'ext4-writeback']:
    campaign(out, DESIGNS, [1.0], trials=int(sys.argv[1]) if len(sys.argv) > 1 else 12, parallel=16, work=work, platform=p,
             seed=3000 + list(PLATFORMS).index(p))
