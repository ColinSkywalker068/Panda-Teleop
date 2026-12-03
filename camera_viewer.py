"""MuJoCo scene with two square LIBERO camera observations."""

import time

import glfw
import mujoco


CAMERA_SIZE = 128
OBSERVATION_CAMERAS = (
    ('agentview', 'Agent view', 'agentview_rgb'),
    ('robot0_eye_in_hand', 'Wrist view', 'eye_in_hand_rgb'),
)
WINDOW_TITLE = 'MuJoCo : Panda Teleop | Cube to Tray'
WINDOW_BUFFER = mujoco.mjtFramebuffer.mjFB_WINDOW
CAMERA_BUFFER = mujoco.mjtFramebuffer.mjFB_OFFSCREEN
FONT = mujoco.mjtFont.mjFONT_NORMAL
WRIST_HOUSING_GROUP = 5


def camera_options(name):
    options = mujoco.MjvOption()
    options.geomgroup[WRIST_HOUSING_GROUP] = name not in ('robot0_eye_in_hand', 'wrist')
    return options


def panes(width, height):
    pad, label, separator = 14, 27, 16
    available = min(round(width * .35) - 2 * pad, (height - 2 * pad - separator - 2 * label) // 2)
    size = max(1, available)
    main = mujoco.MjrRect(0, 0, width - size - 2 * pad, height)
    x = main.width + pad
    bottom = (height - (2 * size + 2 * label + separator)) // 2
    return main, (
        mujoco.MjrRect(x, bottom + size + label + separator, size, size),
        mujoco.MjrRect(x, bottom, size, size),
    )


class CameraViewer:
    def __init__(self, sim):
        self.sim = sim
        self.model, self.data = sim.model, sim.data
        self.window = None
        self.context = None
        self.drag = None
        self.last_draw = 0

    def __enter__(self):
        if not glfw.init():
            raise RuntimeError('GLFW could not start the Panda viewer.')
        self.window = glfw.create_window(1180, 760, WINDOW_TITLE, None, None)
        if not self.window:
            raise RuntimeError('GLFW could not create the Panda viewer window.')
        try:
            glfw.set_window_size_limits(self.window, 620, 480, glfw.DONT_CARE, glfw.DONT_CARE)
            glfw.make_context_current(self.window)
            glfw.swap_interval(0)
            self.context = mujoco.MjrContext(self.model, mujoco.mjtFontScale.mjFONTSCALE_150)
            self.scene = mujoco.MjvScene(self.model, maxgeom=1500)
            self.options = camera_options('overview')
            self.main_camera = self.camera('overview')
            self.feeds = tuple((self.camera(name), label, camera_options(name))
                               for name, label, _ in OBSERVATION_CAMERAS)
            glfw.set_mouse_button_callback(self.window, self.mouse_button)
            glfw.set_cursor_pos_callback(self.window, self.mouse_move)
            glfw.set_scroll_callback(self.window, self.scroll)
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self.window:
            glfw.make_context_current(self.window)
            if self.context is not None:
                self.context.free()
            glfw.destroy_window(self.window)
            self.window = None

    def camera(self, name):
        camera = mujoco.MjvCamera()
        camera.type = mujoco.mjtCamera.mjCAMERA_FIXED
        camera.fixedcamid = self.model.camera(name).id
        return camera

    def is_running(self):
        return not glfw.window_should_close(self.window)

    def free_camera(self):
        if self.main_camera.type == mujoco.mjtCamera.mjCAMERA_FIXED:
            self.main_camera.type = mujoco.mjtCamera.mjCAMERA_FREE
            self.main_camera.lookat[:] = [.43, 0, .25]
            self.main_camera.distance = 1.9
            self.main_camera.azimuth = 121
            self.main_camera.elevation = -30

    def inside_main(self, x):
        width, height = glfw.get_window_size(self.window)
        main, _ = panes(width, height)
        return x < main.width

    def mouse_button(self, window, button, action, mods):
        if button not in (glfw.MOUSE_BUTTON_LEFT, glfw.MOUSE_BUTTON_RIGHT):
            return
        if action == glfw.RELEASE:
            self.drag = None
        elif action == glfw.PRESS:
            x, y = glfw.get_cursor_pos(window)
            if self.inside_main(x):
                self.drag = button, x, y

    def mouse_move(self, window, x, y):
        if self.drag is None:
            return
        button, last_x, last_y = self.drag
        self.drag = button, x, y
        self.free_camera()
        _, height = glfw.get_window_size(window)
        if height > 0:
            action = (mujoco.mjtMouse.mjMOUSE_ROTATE_V if button == glfw.MOUSE_BUTTON_LEFT else
                      mujoco.mjtMouse.mjMOUSE_MOVE_V)
            mujoco.mjv_moveCamera(self.model, action, (x-last_x)/height, (y-last_y)/height,
                                  self.main_camera)

    def scroll(self, window, dx, dy):
        x, _ = glfw.get_cursor_pos(window)
        if self.inside_main(x):
            self.free_camera()
            mujoco.mjv_moveCamera(self.model, mujoco.mjtMouse.mjMOUSE_ZOOM,
                                  0, -.05 * dy, self.main_camera)

    def draw(self):
        width, height = glfw.get_framebuffer_size(self.window)
        if width <= 0 or height <= 0:
            return
        glfw.make_context_current(self.window)
        main, cameras = panes(width, height)
        mujoco.mjr_setBuffer(WINDOW_BUFFER, self.context)
        mujoco.mjr_rectangle(mujoco.MjrRect(0, 0, width, height), .08, .10, .13, 1)
        mujoco.mjv_updateScene(self.model, self.data, self.options, None, self.main_camera,
                               mujoco.mjtCatBit.mjCAT_ALL, self.scene)
        mujoco.mjr_render(main, self.scene, self.context)
        checks = (self.sim.success(), self.sim.button_pressed, self.sim.slider_reached)
        status = '\n'.join('Done' if done else 'Ready' for done in checks)
        mujoco.mjr_overlay(FONT, mujoco.mjtGridPos.mjGRID_TOPLEFT, main,
                           'Place cube in tray\nPress red button\nPush blue slider to green',
                           status, self.context)

        frame = mujoco.MjrRect(0, 0, CAMERA_SIZE, CAMERA_SIZE)
        for dst, (camera, label, options) in zip(cameras, self.feeds):
            mujoco.mjv_updateScene(self.model, self.data, options, None, camera,
                                   mujoco.mjtCatBit.mjCAT_ALL, self.scene)
            mujoco.mjr_setBuffer(CAMERA_BUFFER, self.context)
            mujoco.mjr_render(frame, self.scene, self.context)
            mujoco.mjr_blitBuffer(frame, dst, True, False, self.context)
            mujoco.mjr_setBuffer(WINDOW_BUFFER, self.context)
            title = mujoco.MjrRect(dst.left, dst.bottom + dst.height, dst.width, 27)
            mujoco.mjr_label(title, FONT, label, .08, .10, .13, 1, .90, .94, .97, self.context)

    def sync(self):
        glfw.make_context_current(self.window)
        glfw.poll_events()
        now = time.monotonic()
        if now - self.last_draw >= .04:
            self.draw()
            glfw.swap_buffers(self.window)
            self.last_draw = now

