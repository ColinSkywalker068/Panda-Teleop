# Rebuilding the controller APK

The prebuilt APK in the project root works with the native Windows launcher. To rebuild it from `MainActivity.java` and `AndroidManifest.xml`, use the original Windows build recipe in `build.py`. It uses Windows Android SDK tools and runs Java 17 and `keytool` in a WSL distribution named `Ubuntu`. Keep the source, dependencies, and output on a Windows drive mounted under `/mnt` in WSL.

Create `.android-build` next to `build.py`, or set `PANDA_ANDROID_TOOLS` to an existing directory with the following contents.

| Location in the tools directory | Contents |
| --- | --- |
| `android-34-ext12/` | Android SDK Platform 34 extension 12, including `android.jar` |
| `android-14/` | Windows Android SDK Build-Tools 34.0.0, including `aapt2.exe`, `zipalign.exe`, and the accompanying JARs |
| `ecj.jar` | Eclipse compiler for Java, Maven coordinate `org.eclipse.jdt:ecj:3.40.0` |
| `arengine/` | Extracted Huawei Maven AAR `com.huawei.hms:arenginesdk:4.0.0.5`, including `classes.jar`, `jni/arm64-v8a/`, and `assets/` |

From the repository root in PowerShell, run the following commands.

```powershell
New-Item -ItemType Directory -Force Android\.android-build | Out-Null
py -3.12 Android\build.py Android\MainActivity.java Android\AndroidManifest.xml Android\.android-build\controller.apk
```

Choose a password when prompted. The build creates a local debug signing key beside the output APK and reuses it on subsequent builds with the same output path. Android requires the same signing key for in-place updates. Keep using the bundled APK if you want to update an installation signed with the original key.
