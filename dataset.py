from datetime import datetime, timezone

import glfw
import h5py
import mujoco
import numpy as np

from camera_viewer import CAMERA_SIZE, OBSERVATION_CAMERAS, camera_options


class Episode:
    def __init__(self, folder, model, tracking_source='aruco_board'):
        self.folder = folder
        self.model = model
        self.tracking_source = tracking_source
        self.file = None
        self.renderer = None
        self.render_context = None
        self.camera_options = {name: camera_options(name) for name, _, _ in OBSERVATION_CAMERAS}

    @property
    def active(self):
        return self.file is not None

    def start(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"panda-{datetime.now(timezone.utc):%Y%m%d-%H%M%S-%f}Z.hdf5"
        self.renderer = mujoco.Renderer(self.model, height=CAMERA_SIZE, width=CAMERA_SIZE)
        self.render_context = glfw.get_current_context()
        try:
            self.file = h5py.File(path, 'x')
            self.file.attrs.update(schema_version=2, task='Put the cube in the tray',
                                   frame='MuJoCo world', quaternion_order='wxyz',
                                   control_period_s=.02, camera_sample_interval_s=.10,
                                   tracking_source=self.tracking_source)
            self.file.attrs['additional_tasks'] = 'Press red button; push blue slider to green'
        except Exception:
            self.finish()
            raise
        print(f'Recording {path}', flush=True)

    def add(self, name, value):
        value = np.asarray(value)
        ds = self.file.get(name)
        if ds is None:
            ds = self.file.create_dataset(name, shape=(0, *value.shape), maxshape=(None, *value.shape),
                                          dtype=value.dtype, chunks=True,
                                          compression='lzf' if value.ndim == 3 else None)
        ds.resize(ds.shape[0] + 1, axis=0)
        ds[-1] = value

    def sample(self, sim, target_pos, target_rot, closed, tracked, held, phone_pose):
        data = sim.data
        position, rotation = sim.pose()
        target_quat, eef_quat = np.empty(4), np.empty(4)
        mujoco.mju_mat2Quat(target_quat, np.ascontiguousarray(target_rot).ravel())
        mujoco.mju_mat2Quat(eef_quat, np.ascontiguousarray(rotation).ravel())
        cube = data.body('cube')
        fields = {
            'sim_time_s': data.time,
            'observation/qpos': data.qpos,
            'observation/qvel': data.qvel,
            'observation/eef_position_m': position,
            'observation/eef_quat_wxyz': eef_quat,
            'observation/cube_position_m': cube.xpos,
            'observation/cube_quat_wxyz': cube.xquat,
            'observation/button_travel_m': data.qpos[sim.button_qpos],
            'observation/slider_travel_m': data.qpos[sim.slider_qpos],
            'action/target_position_m': target_pos,
            'action/target_quat_wxyz': target_quat,
            'action/mujoco_ctrl': data.ctrl,
            'action/gripper_closed': closed,
            'controller/tracked': tracked,
            'controller/clutch_held': held,
            'controller/phone_position_m': phone_pose.position if phone_pose else np.full(3, np.nan),
            'controller/phone_rotation': phone_pose.rotation if phone_pose else np.full((3, 3), np.nan),
            'task/success': sim.success(),
            'task/button_pressed': sim.button_pressed,
            'task/slider_reached': sim.slider_reached,
        }
        for key, value in fields.items():
            self.add(key, value)
        count = self.file['sim_time_s'].shape[0]
        if (count - 1) % 5 == 0:
            self.add('camera/sim_time_s', data.time)
            for camera, _, key in OBSERVATION_CAMERAS:
                self.renderer.update_scene(data, camera=camera, scene_option=self.camera_options[camera])
                self.add(f'camera/{key}', self.renderer.render())
        if count % 25 == 0:
            self.file.flush()

    def finish(self):
        if self.file is not None:
            rows = self.file.get('task/success')
            self.file.attrs['success'] = bool(rows is not None and len(rows) and rows[-1])
            for name in ('button_pressed', 'slider_reached'):
                rows = self.file.get(f'task/{name}')
                self.file.attrs[name] = bool(rows is not None and len(rows) and rows[-1])
            self.file.close()
            self.file = None
            print('Demonstration saved.', flush=True)
        if self.renderer is not None:
            # The viewer may have made its own OpenGL context current since capture.
            if self.render_context:
                glfw.make_context_current(self.render_context)
            self.renderer.close()
            self.renderer = None
            self.render_context = None

