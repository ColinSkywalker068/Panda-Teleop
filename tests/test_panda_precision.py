import sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from panda_teleop import Phone, adjusted_target
initial = np.array([.50, 0, .23])
rotation = Rotation.from_euler('x', 18, degrees=True).as_matrix()
p, r = adjusted_target(initial + [.04, 0, -.02], rotation, initial, np.eye(3), True, True)
np.testing.assert_allclose(p, [.51, 0, .225])
np.testing.assert_allclose(r, np.eye(3))
_, r = adjusted_target(initial, rotation, initial, np.eye(3), True, False)
assert abs(Rotation.from_matrix(r).magnitude() - np.radians(4.5)) < 1e-8
phone = Phone()
phone.command({'type':'fine'})
phone.command({'type':'wrist_lock'})
assert phone.status()['fine'] and phone.status()['wrist_lock']
phone.held = True
phone.received = float('inf')
phone.command({'type':'fine'})
assert phone.status()['fine']
print('Fine gain, wrist lock, and no gain changes while held passed.')
