from collections import deque
from contextlib import contextmanager
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import threading
import time
from urllib.parse import urlsplit

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from camera_viewer import CameraViewer
from dataset import Episode
from sim import Simulation
from tracking import CameraPose, Tracker, board_image

ROOT = Path(__file__).resolve().parent
ADB = shutil.which('adb') or Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'scrcpy' / 'adb.exe'
PORT = 48765
URL = f'http://127.0.0.1:{PORT}'
ENDPOINT = f'tcp:{PORT}'
TOKEN = secrets.token_urlsafe(24)
ANDROID_ACTIVITY = 'local.panda.arprobe/.MainActivity'
STEP = .02
STALE = .40
# Camera right, down and forward map to robot right, down and forward.
CAMERA_TO_WORLD = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], dtype=float)
OPENGL_TO_CAMERA = np.diag([1, -1, -1])


def decode_native_pose(payload):
    tracked = payload.get('tracked')
    if type(tracked) is not bool:
        raise ValueError('Invalid tracking state')
    if not tracked:
        return None
    position = np.asarray(payload.get('position'), dtype=float)
    quaternion = np.asarray(payload.get('rotation_xyzw'), dtype=float)
    if (position.shape != (3,) or quaternion.shape != (4,) or
            not np.all(np.isfinite(position)) or np.max(np.abs(position)) > 100 or
            not np.all(np.isfinite(quaternion)) or not .95 < np.linalg.norm(quaternion) < 1.05):
        raise ValueError('Invalid camera pose')
    orientation = Rotation.from_quat(quaternion).as_matrix() @ OPENGL_TO_CAMERA
    return CameraPose(position, orientation)


class Phone:
    def __init__(self):
        self.lock = threading.Lock()
        self.frame_lock = threading.Lock()
        self.tracker = Tracker()
        self.pose = None
        self.session = None
        self.received = -float('inf')
        self.anchor = None
        self.held = False
        self.events = deque(maxlen=32)
        self.state = {'closed': False, 'recording': False, 'success': False,
                      'fine': False, 'wrist_lock': False}

    def current(self, now):
        if now - self.received > STALE:
            self.pose = self.anchor = None
            self.held = False
        return self.pose

    def update(self, frame):
        with self.frame_lock:
            gray = cv2.imdecode(np.frombuffer(frame, np.uint8), cv2.IMREAD_GRAYSCALE)
            if gray is None:
                raise ValueError('Invalid JPEG')
            pose = self.tracker.detect(gray)
            with self.lock:
                self.current(time.monotonic())
                self.pose, self.received = pose, time.monotonic()
                if pose is None:
                    self.anchor = None
                    self.held = False
                return pose is not None

    def command(self, command):
        with self.lock:
            pose = self.current(time.monotonic())
            name = command.get('type')
            if name == 'clutch' and type(command.get('held')) is bool:
                if not command['held']:
                    self.held = False
                    self.anchor = None
                elif pose is not None and not self.held:
                    self.held = True
                    self.anchor = pose
            elif name in ('fine', 'wrist_lock'):
                if not self.held:
                    self.state[name] = not self.state[name]
            elif name in ('grip', 'record', 'reset'):
                if name == 'reset':
                    self.held = False
                    self.anchor = None
                self.events.append(name)
            else:
                raise ValueError('Unknown command')

    def native(self, payload):
        session = payload.get('session')
        if not isinstance(session, str) or not 1 <= len(session) <= 40:
            raise ValueError('Invalid AR session')
        pose = decode_native_pose(payload)
        with self.lock:
            now = time.monotonic()
            self.current(now)
            if pose is None or self.session != session:
                self.held = False
                self.anchor = None
            self.session, self.pose, self.received = session, pose, now
        return self.status()

    def status(self):
        with self.lock:
            pose = self.current(time.monotonic())
            return dict(self.state, held=self.held, tracked=pose is not None)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, code, body=b'', mime='application/json'):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, value):
        self.respond(200, json.dumps(value).encode())

    def local_host(self):
        return self.headers.get('Host') == f'127.0.0.1:{PORT}'

    def do_GET(self):
        if not self.local_host():
            self.respond(403)
            return
        path = urlsplit(self.path).path
        if path == '/status':
            self.send_json(self.server.phone.status())
        elif self.server.native and path == '/native-config':
            self.send_json({'key': TOKEN})
        elif path == '/controller':
            page = (ROOT / 'controller.html').read_bytes().replace(b'__CONTROLLER_KEY__', TOKEN.encode())
            self.respond(200, page, 'text/html; charset=utf-8')
            print('Phone controller page loaded.', flush=True)
        elif path == '/board.png':
            self.respond(200, self.server.board, 'image/png')
        else:
            self.respond(404)

    def do_POST(self):
        if not self.local_host() or not secrets.compare_digest(
            self.headers.get('X-Controller-Key', '').encode(), TOKEN.encode()
        ):
            self.respond(403)
            return
        input_path = '/pose' if self.server.native else '/frame'
        if self.path not in ('/command', input_path):
            self.respond(404)
            return
        self.connection.settimeout(2)
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 1 <= length <= (350_000 if self.path == '/frame' else 512):
                raise ValueError('Invalid request size')
            body = self.rfile.read(length)
            if self.path == '/frame':
                self.send_json({'tracked': self.server.phone.update(body)})
            else:
                payload = json.loads(body)
                if not isinstance(payload, dict):
                    raise ValueError('Invalid payload')
                if self.path == '/pose':
                    self.send_json(self.server.phone.native(payload))
                else:
                    self.server.phone.command(payload)
                    self.send_json(self.server.phone.status())
        except (ValueError, TypeError, OverflowError, TimeoutError, cv2.error):
            self.respond(400)


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def adb(*args):
    return subprocess.run([str(ADB), '-d', *args], check=True, capture_output=True,
                          text=True, timeout=12).stdout.strip()


@contextmanager
def bridge(native):
    with Server(('127.0.0.1', PORT), Handler) as server:
        server.native = native
        server.phone = Phone()
        server.board = cv2.imencode('.png', board_image())[1].tobytes()
        adb('reverse', ENDPOINT, ENDPOINT)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            if native:
                result = adb('shell', 'am', 'start', '-n', ANDROID_ACTIVITY)
            else:
                result = adb('shell', 'am', 'start', '-a', 'android.intent.action.VIEW',
                             '-d', f'{URL}/controller?visit={secrets.token_hex(4)}')
            if 'Error' in result:
                raise RuntimeError(result)
            print('Phone controller: Panda Teleop for Android' if native else
                  f'Phone controller: {URL}/controller', flush=True)
            yield server.phone
        finally:
            server.shutdown()
            thread.join()
            try:
                adb('reverse', '--remove', ENDPOINT)
            except (OSError, subprocess.SubprocessError):
                pass


def native_world_frame(anchor):
    forward = anchor.rotation[:, 2].copy()
    forward[1] = 0
    norm = np.linalg.norm(forward)
    if norm < .20:
        # The right axis gives heading when the camera is aimed near vertical.
        right = anchor.rotation[:, 0].copy()
        right[1] = 0
        forward = np.cross([0, 1, 0], right)
        norm = np.linalg.norm(forward)
    forward /= norm
    up = np.array([0, 1, 0], dtype=float)
    return np.stack((forward, np.cross(up, forward), up))


def pose_target(phone_pose, anchor, eef_position, eef_rotation, world_frame=None):
    if world_frame is None:
        world_frame = CAMERA_TO_WORLD @ anchor.rotation.T
    delta = phone_pose.position - anchor.position
    rotation = world_frame @ (phone_pose.rotation @ anchor.rotation.T) @ world_frame.T
    return eef_position + world_frame @ delta, rotation @ eef_rotation


def adjusted_target(position, rotation, initial_position, initial_rotation, fine, wrist_lock):
    if fine:
        position = initial_position + .25 * (position - initial_position)
    if wrist_lock:
        rotation = initial_rotation
    elif fine:
        delta = Rotation.from_matrix(rotation @ initial_rotation.T).as_rotvec()
        rotation = Rotation.from_rotvec(.25 * delta).as_matrix() @ initial_rotation
    return position, rotation


def advance_target(position, rotation, desired_position, desired_rotation, fine):
    translation_blend, translation_limit, rotation_blend, rotation_limit = (
        (.38, .004, .35, .035) if fine else (.60, .008, .55, .070)
    )
    shift = desired_position - position
    turn = Rotation.from_matrix(desired_rotation @ rotation.T).as_rotvec()
    next_position = position + shift * min(
        translation_blend, translation_limit / max(np.linalg.norm(shift), 1e-9)
    )
    next_rotation = Rotation.from_rotvec(turn * min(
        rotation_blend, rotation_limit / max(np.linalg.norm(turn), 1e-9)
    )).as_matrix() @ rotation
    return next_position, next_rotation


def main(native=True):
    sim = Simulation()
    episode = Episode(ROOT / 'recordings', sim.model, 'huawei_ar_engine' if native else 'aruco_board')
    target_pos, target_rot = (value.copy() for value in sim.pose())
    closed = False
    active_anchor = None
    active_session = world_frame = None
    try:
        with bridge(native) as phone, CameraViewer(sim) as viewer:
            print('Scan the room, then hold Move on the phone.' if native else
                  'Point the rear camera at Tracking Board.html. Start the camera on the phone.', flush=True)
            while viewer.is_running():
                start = time.monotonic()
                with phone.lock:
                    pose = phone.current(start)
                    anchor = phone.anchor
                    session = phone.session
                    fine, wrist_lock = phone.state['fine'], phone.state['wrist_lock']
                    events = tuple(phone.events)
                    phone.events.clear()
                for event in events:
                    if event == 'grip':
                        closed = not closed
                    elif event == 'record':
                        episode.finish() if episode.active else episode.start()
                    elif event == 'reset':
                        episode.finish()
                        sim.reset()
                        target_pos, target_rot = (value.copy() for value in sim.pose())
                        closed = False
                        active_anchor = anchor = None
                        world_frame = None
                if pose is not None and anchor is not None:
                    if active_anchor is not anchor:
                        active_anchor = anchor
                        eef_pos, eef_rot = (value.copy() for value in sim.pose())
                        target_pos, target_rot = eef_pos.copy(), eef_rot.copy()
                        if native and (world_frame is None or active_session != session):
                            world_frame = native_world_frame(anchor)
                            active_session = session
                    desired_pos, desired_rot = pose_target(pose, anchor, eef_pos, eef_rot, world_frame)
                    desired_pos, desired_rot = adjusted_target(
                        desired_pos, desired_rot, eef_pos, eef_rot, fine, wrist_lock
                    )
                    desired_pos = np.clip(desired_pos, [.27, -.35, .019], [.71, .35, .55])
                    target_pos, target_rot = advance_target(target_pos, target_rot, desired_pos, desired_rot, fine)
                else:
                    active_anchor = None
                sim.step(target_pos, target_rot, closed)
                success = sim.success()
                if episode.active:
                    episode.sample(sim, target_pos, target_rot, closed, pose is not None, anchor is not None, pose)
                with phone.lock:
                    phone.state.update(closed=closed, recording=episode.active, success=success)
                viewer.sync()
                time.sleep(max(0, STEP - (time.monotonic() - start)))
    finally:
        episode.finish()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--board', action='store_true', help='Use the USB browser controller and tracking board')
    args = parser.parse_args()
    try:
        main(native=not args.board)
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(getattr(exc, 'stderr', None) or exc, flush=True)
        raise SystemExit(1)

