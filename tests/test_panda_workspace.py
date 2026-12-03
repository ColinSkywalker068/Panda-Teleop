from pathlib import Path
import sys
import mujoco
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sim import Simulation
from camera_viewer import OBSERVATION_CAMERAS

sim = Simulation()
for name in ('room_floor', 'wall_rear', 'wall_side', 'table_leg_ne', 'panda_pedestal', 'cabinet_case'):
    geom = sim.model.geom(name)
    assert geom.contype[0] == geom.conaffinity[0] == 0
assert sim.model.geom('cube_collider').type[0] == mujoco.mjtGeom.mjGEOM_SDF
np.testing.assert_allclose(sim.model.geom('table_top').pos, [.495,0,-.026])
np.testing.assert_allclose(sim.model.geom('table_top').size, [.395,.475,.026])
with mujoco.Renderer(sim.model, height=128, width=128) as renderer:
    for name, _, _ in OBSERVATION_CAMERAS:
        renderer.update_scene(sim.data, camera=name)
        rgb = renderer.render()
        assert rgb.shape == (128,128,3) and rgb.std() > 8
print('Room is visual-only, task collision geoms are intact, and both observation cameras render.')

