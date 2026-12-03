# Panda model source

`panda.xml` and its meshes come from the [MuJoCo Menagerie Franka Emika Panda model](https://github.com/google-deepmind/mujoco_menagerie/tree/370c43965323c0944b433b202aac5058b5f907a9/franka_emika_panda), commit `370c43965323c0944b433b202aac5058b5f907a9`. See the accompanying license.

This copy adds a tool center point and wrist camera at the gripper and removes the original home keyframe. `sim.py` applies the home state after loading the combined model with its free-moving cube.

`scene.xml` defines the tabletop, tray, overview camera, and cube. The cube's contact geom uses MuJoCo's native mesh SDF. The tray uses separate box geoms for its floor and walls.

`workspace.xml` adapts the [LIBERO tabletop arena](https://github.com/Lifelong-Robot-Learning/LIBERO/blob/8f1084e3132a39270c3a13ebe37270a43ece2a01/libero/libero/assets/scenes/libero_tabletop_base_style.xml) to this scene. The wood, porcelain-floor, and plaster texture files come from the [LIBERO texture directory](https://github.com/Lifelong-Robot-Learning/LIBERO/tree/8f1084e3132a39270c3a13ebe37270a43ece2a01/libero/libero/assets/textures), with the repository license included in `libero-textures/LICENSE`. Table supports, the cabinet, and the noticeboard are local geometry.
