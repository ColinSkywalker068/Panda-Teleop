from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mujoco
import numpy as np
from sim import Simulation
s = Simulation()
assert s.model.geom('cube_collider').type[0] == mujoco.mjtGeom.mjGEOM_SDF
_, rot = s.pose()
def move(position, closed, n=80):
    for _ in range(n):
        s.step(np.array(position), rot, closed)
    print(round(s.data.time, 1), 'goal', position, 'tcp', s.pose()[0].round(4),
        'cube', s.data.xpos[s.cube].round(4), 'fingers', s.data.qpos[7:9].round(4),
        'success', s.success(), flush=True)
move([.53,-.16,.24], False)
move([.53,-.16,.030], False)
move([.53,-.16,.030], True, 45)
move([.53,-.16,.24], True)
assert s.data.xpos[s.cube, 2] > .15
move([.53,.17,.24], True)
move([.53,.17,.068], True)
move([.53,.17,.068], False, 65)
move([.53,.17,.22], False)
assert s.success()
