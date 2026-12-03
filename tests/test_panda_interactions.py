import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sim import Simulation
sim = Simulation()
_, rotation = sim.pose()
def move(x,y,z,n=70):
    for _ in range(n):
        sim.step(np.array([x,y,z]),rotation,True)
assert not sim.button_pressed and not sim.slider_reached
move(.35,-.27,.16)
move(.35,-.27,.027)
assert sim.button_pressed
move(.35,-.27,.16)
assert sim.data.joint('button_slide').qpos[0] < .003
assert sim.button_pressed
move(.68,-.042,.12)
move(.68,-.042,.049)
move(.68,.257,.049,140)
assert sim.slider_reached, sim.data.joint('slider_slide').qpos
sim.reset()
assert not sim.button_pressed and not sim.slider_reached
print('Simulated gripper presses and releases the button, pushes the slider, and resets both tasks.')
