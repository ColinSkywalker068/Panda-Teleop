from pathlib import Path
import sys
import tempfile
import h5py
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sim import Simulation
from dataset import Episode
from camera_viewer import panes

for width,height in ((1180,760),(660,520),(1920,1080)):
    main,cameras = panes(width,height)
    assert main.width > width / 2
    assert len(cameras) == 2
    for pane in cameras:
        assert pane.left > main.width
        assert pane.width == pane.height
        assert pane.bottom >= 0 and pane.bottom + pane.height <= height
    assert cameras[0].bottom > cameras[1].bottom + cameras[1].height

sim = Simulation()
assert sim.model.camera('agentview').fovy[0] == 45
assert sim.model.camera('robot0_eye_in_hand').fovy[0] == 75
with tempfile.TemporaryDirectory() as folder:
    episode = Episode(Path(folder),sim.model)
    episode.start()
    try:
        pos,rot=sim.pose()
        sim.step(pos,rot,False)
        episode.sample(sim,pos,rot,False,False,False,None)
    finally:
        episode.finish()
    with h5py.File(next(Path(folder).glob('*.hdf5'))) as f:
        assert f.attrs['schema_version'] == 2
        agent,wrist = [f['camera/'+name][0] for name in ('agentview_rgb','eye_in_hand_rgb')]
        assert agent.shape == wrist.shape == (128,128,3)
        assert np.std(agent) > 3 and np.std(wrist) > 3 and not np.array_equal(agent,wrist)
print('Right sidebar layout, camera parameters, and both 128×128 recording streams passed.')

