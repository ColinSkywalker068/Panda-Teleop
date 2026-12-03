# Panda Teleop

Control a simulated Franka Panda arm from a Huawei Android phone over USB. The native app tracks the phone's position and orientation with Huawei AR Engine. Hold the move button to guide the gripper, release it to reposition your hand, and tap to open or close the fingers.

The MuJoCo scene includes a cube and tray, a spring-loaded button, and a slider. The recorder writes HDF5 episodes with joint states, end-effector and phone poses, commands, task outcomes, and two 128 × 128 RGB views from the simulated cameras.

## Windows setup

1. Extract the ZIP or clone this repository. Install 64-bit Python 3.12 and Android SDK Platform-Tools. Put the directory containing `adb.exe` on your PATH.
2. Open PowerShell in the project folder and run the following commands.

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. On a compatible ARM64 Huawei phone with Android 10 or later and Huawei AR Engine installed, enable USB debugging, connect a data-capable USB cable, unlock the screen, and accept the debugging prompt. With one phone connected, run the following commands. The phone should appear as `device` in the first command's output.

   ```powershell
   adb devices
   adb -d install -r ".\Panda Teleop.apk"
   & ".\Start Panda Teleop.cmd"
   ```

4. Allow camera access and move the phone gently until it shows **Tracking**. Hold **Hold to move** to guide the arm. **Fine** reduces translation and rotation to one quarter, and **Lock wrist** holds the tool orientation. Tap **Record demo** and **Save demo** to write an episode under `recordings/`.

The launcher connects the Android app to the PC using `adb reverse` on TCP port 48765. If you use the scrcpy installation under `%LOCALAPPDATA%\Programs\scrcpy`, the launcher also recognizes its bundled ADB. For the one-time installation commands above, use the full path to that `adb.exe` if it is outside PATH.

For the browser controller, display `Tracking Board.html` on the PC and run `& ".\Start Panda Teleop.cmd" --board` in PowerShell. See [How to play](How%20to%20play.txt) for the task controls and recording details.

## Project files

- `Android/` contains the phone app's Java source, manifest, and optional APK build instructions. The signed APK in the project root is ready to install.
- `panda_teleop.py` handles the USB bridge and maps phone motion to gripper targets. `sim.py`, `camera_viewer.py`, and `dataset.py` run the simulation, display the cameras, and record episodes.
- `tests/` contains standalone checks for pose tracking, arm motion, physical interactions, and camera recording. For example, run `.\.venv\Scripts\python.exe tests/test_panda_task.py` to exercise cube placement without a phone.
- `assets/` includes the scene, meshes, textures, and upstream licenses. See [model and texture credits](assets/UPSTREAM.md).
