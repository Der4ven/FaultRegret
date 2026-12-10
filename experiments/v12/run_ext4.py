"""Real-ext4 crash campaign (default mount options), 19 designs x 4 update rates."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from faultregret.injectors.designs2 import DESIGNS
from faultregret.injectors.ext4crash import campaign
campaign(os.path.join(os.path.dirname(__file__), 'ext4_results.json'), DESIGNS, [0.1, 1.0, 10.0, 100.0],
         trials=int(sys.argv[1]) if len(sys.argv) > 1 else 12, parallel=16)
