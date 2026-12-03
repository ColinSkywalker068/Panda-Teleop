import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from panda_teleop import Phone, decode_native_pose, pose_target, native_world_frame

session = 'test'
anchor = decode_native_pose({'tracked':True, 'position':[0,0,0], 'rotation_xyzw':[0,0,0,1]})
pose = decode_native_pose({'tracked':True, 'position':[.02,.04,-.03], 'rotation_xyzw':[0,0,0,1]})
frame = native_world_frame(anchor)
position, rotation = pose_target(pose, anchor, np.array([.5,0,.2]), np.eye(3), frame)
np.testing.assert_allclose(position, [.53,-.02,.24])
np.testing.assert_allclose(rotation, np.eye(3))
phone = Phone()
phone.native({'session':session, 'tracked':True, 'position':[0,0,0], 'rotation_xyzw':[0,0,0,1]})
phone.command({'type':'clutch','held':True})
assert phone.status()['held']
phone.native({'session':'new', 'tracked':True, 'position':[0,0,0], 'rotation_xyzw':[0,0,0,1]})
assert not phone.status()['held']
phone.native({'session':'new', 'tracked':False})
assert not phone.status()['tracked']
print('Huawei pose axes, world-relative motion and session reset passed.')

