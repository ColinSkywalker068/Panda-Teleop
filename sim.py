"""Franka Panda task model and Cartesian gripper control."""

from pathlib import Path

import mujoco
import numpy as np


CONTROL_DT = 0.02
HOME = np.array([0, 0, 0, -np.pi / 2, 0, np.pi / 2, -np.pi / 4])


class Simulation:
    def __init__(self):
        scene = Path(__file__).resolve().parent / 'assets' / 'scene.xml'
        self.model = mujoco.MjModel.from_xml_path(str(scene))
        self.data = mujoco.MjData(self.model)
        self.tcp = self.model.site('tcp').id
        self.cube = self.model.body('cube').id
        self.tray = self.model.body('tray').id
        self.button_qpos = self.model.joint('button_slide').qposadr[0]
        self.slider_qpos = self.model.joint('slider_slide').qposadr[0]
        self.substeps = round(CONTROL_DT / self.model.opt.timestep)
        self.jacobian = np.zeros((6, self.model.nv))
        self.regularizer = np.eye(6) * .045**2
        self.lower, self.upper = self.model.actuator_ctrlrange[:7].T
        self.reset()

    def reset(self):
        mujoco.mj_resetData(self.model, self.data)
        self.data.qpos[:7] = HOME
        self.data.qpos[7:9] = .04
        self.data.ctrl[:7] = HOME
        self.data.ctrl[7] = 255
        self.button_pressed = False
        self.slider_reached = False
        mujoco.mj_forward(self.model, self.data)

    def pose(self):
        return self.data.site_xpos[self.tcp].copy(), self.data.site_xmat[self.tcp].reshape(3, 3).copy()

    def step(self, target_xyz, target_rotation_matrix, closed):
        xyz, rotation = self.pose()
        current_q = np.empty(4)
        target_q = np.empty(4)
        rotation_error = np.empty(3)
        mujoco.mju_mat2Quat(current_q, rotation.reshape(-1))
        mujoco.mju_mat2Quat(target_q, np.asarray(target_rotation_matrix).reshape(-1))
        mujoco.mju_subQuat(rotation_error, target_q, current_q)
        translation_error = np.clip(np.asarray(target_xyz) - xyz, -.04, .04)
        error = np.r_[translation_error, np.clip(rotation @ rotation_error, -.16, .16)]

        mujoco.mj_jacSite(self.model, self.data, self.jacobian[:3], self.jacobian[3:], self.tcp)
        jacobian = self.jacobian[:, :7]
        correction = jacobian.T @ np.linalg.solve(jacobian @ jacobian.T + self.regularizer, error)
        proposal = self.data.qpos[:7] + np.clip(correction, -.10, .10)
        self.data.ctrl[:7] = np.clip(proposal, self.lower + .01, self.upper - .01)
        self.data.ctrl[7] = 0 if closed else 255
        for _ in range(self.substeps):
            self.data.qfrc_applied[:7] = self.data.qfrc_bias[:7]
            mujoco.mj_step(self.model, self.data)
            self.button_pressed |= bool(self.data.qpos[self.button_qpos] >= .013)
            self.slider_reached |= bool(self.data.qpos[self.slider_qpos] >= .169)
        mujoco.mj_forward(self.model, self.data)

    def success(self):
        delta = self.data.xpos[self.cube] - self.data.xpos[self.tray]
        cube_dof = self.model.joint('cube_free').dofadr[0]
        speed = np.linalg.norm(self.data.qvel[cube_dof:cube_dof + 3])
        return bool(
            self.data.ctrl[7] > 250 and
            abs(delta[0]) < .052 and abs(delta[1]) < .047 and
            .027 < delta[2] < .055 and speed < .035
        )
