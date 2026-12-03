from dataclasses import dataclass

import cv2
import numpy as np


BOARD_SIZE = .20
MARKER_SIZE = .076
STARTS = ((.014, .014), (.110, .014), (.014, .110), (.110, .110))
DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def board_image():
    image = np.full((800, 800), 255, np.uint8)
    scale = len(image) / BOARD_SIZE
    size = round(MARKER_SIZE * scale)
    for index, (x, y) in enumerate(STARTS):
        col, row = round(x * scale), round(y * scale)
        image[row:row + size, col:col + size] = cv2.aruco.generateImageMarker(DICTIONARY, index, size)
    return image


def focal_matrix(width, height):
    # Starting estimate for a normal rear camera at 1x. Printed scale sets system units.
    focal = .95 * max(width, height)
    return np.array([[focal, 0, width / 2], [0, focal, height / 2], [0, 0, 1]], dtype=float)


@dataclass
class CameraPose:
    position: np.ndarray
    rotation: np.ndarray


class Tracker:
    def __init__(self):
        params = cv2.aruco.DetectorParameters()
        params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        self.detector = cv2.aruco.ArucoDetector(DICTIONARY, params)

    def detect(self, gray):
        corners, ids, _ = self.detector.detectMarkers(gray)
        if ids is None:
            return None
        object_points = []
        image_points = []
        for quad, index in zip(corners, ids.ravel()):
            if not 0 <= index < len(STARTS):
                continue
            x, y = STARTS[index]
            s = MARKER_SIZE
            object_points.extend(((x, y, 0), (x+s, y, 0), (x+s, y+s, 0), (x, y+s, 0)))
            image_points.extend(quad.reshape(4, 2))
        if len(object_points) < 8:
            return None
        world = np.array(object_points, dtype=float)
        pixels = np.array(image_points, dtype=float)
        k = focal_matrix(gray.shape[1], gray.shape[0])
        ok, rvec, tvec = cv2.solvePnP(world, pixels, k, None, flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok or not .12 < tvec[2, 0] < 3:
            return None
        reprojection, _ = cv2.projectPoints(world, rvec, tvec, k, None)
        error = np.linalg.norm(reprojection.reshape(-1, 2) - pixels, axis=1)
        if np.sqrt(np.mean(error**2)) > 2.5:
            return None
        rotation, _ = cv2.Rodrigues(rvec)
        return CameraPose(-rotation.T @ tvec[:, 0], rotation.T)

