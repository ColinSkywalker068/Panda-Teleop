from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cv2
import numpy as np
from tracking import Tracker, board_image, focal_matrix, BOARD_SIZE

tracker = Tracker()
pixels = board_image()
h, w = pixels.shape
physical_corners = np.array([[0,0,0],[BOARD_SIZE,0,0],[BOARD_SIZE,BOARD_SIZE,0],[0,BOARD_SIZE,0]], dtype=float)
source = np.float32([[0,0],[w,0],[w,h],[0,h]])
camera_matrix = focal_matrix(640,480)
blank = np.full((480,640),255,np.uint8)

def sample(translation, angle):
    rvec = np.asarray(angle, dtype=float)
    tvec = np.asarray(translation, dtype=float)
    projected, _ = cv2.projectPoints(physical_corners,rvec,tvec,camera_matrix,None)
    transform = cv2.getPerspectiveTransform(source, projected.reshape(4,2).astype(np.float32))
    img = cv2.warpPerspective(pixels,transform,(640,480),dst=blank.copy(),borderMode=cv2.BORDER_TRANSPARENT)
    pose = tracker.detect(img)
    assert pose is not None
    rotation, _ = cv2.Rodrigues(rvec)
    np.testing.assert_allclose(pose.position,-rotation.T @ tvec,atol=.009)
    np.testing.assert_allclose(pose.rotation,rotation.T,atol=.04)

sample([-.10,-.11,.45],[.12,.1,.04])
sample([-.04,-.13,.38],[.15,-.12,.11])
assert tracker.detect(blank) is None
print('Printed-board tracker recovers translation and rotation; blank frame rejected.')

