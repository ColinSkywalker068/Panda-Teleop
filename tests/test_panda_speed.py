import sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from panda_teleop import advance_target
from sim import Simulation

p = np.array([.55,0,.45])
r = np.eye(3)
desired = p + [.10,0,0]
turn = Rotation.from_rotvec([0,0,.45]).as_matrix()

for fine, meters, radians in [(True, .004, .035), (False, .008, .070)]:
    next_p, next_r = advance_target(p, r, desired, turn, fine)
    np.testing.assert_allclose(np.linalg.norm(next_p-p), meters)
    np.testing.assert_allclose(Rotation.from_matrix(next_r).magnitude(), radians)

def robot_step_count(fine):
    sim = Simulation()
    home, r = sim.pose()
    end = home + [0,.14,0]
    p = home
    for i in range(100):
        p, command_r = advance_target(p, r, end, r, fine)
        sim.step(p, command_r, False)
        if np.linalg.norm(sim.pose()[0] - end) < .018:
            return i + 1
    raise AssertionError('Robot did not reach the target')
slow, fast = robot_step_count(True), robot_step_count(False)
assert fast < .8 * slow, (slow, fast)
print(f'Same 14 cm commanded move reached in {fast} normal-mode steps vs {slow} at the original speed.')
