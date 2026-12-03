package local.panda.arprobe;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.opengl.GLES11Ext;
import android.opengl.GLES20;
import android.opengl.GLSurfaceView;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Log;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import com.huawei.hiar.ARCamera;
import com.huawei.hiar.ARFrame;
import com.huawei.hiar.ARPose;
import com.huawei.hiar.ARSession;
import com.huawei.hiar.ARWorldTrackingConfig;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

public class MainActivity extends Activity implements GLSurfaceView.Renderer {
    private static final String TAG = "PandaTeleopAR";
    private static final String USB = "http://127.0.0.1:48765";
    private static final int TEXT = 0xffeef5f7, MUTED = 0xffaebfc6, MINT = 0xffa6f1ce;
    private static final int SURFACE = 0xff253940, BACKGROUND = 0xff101d22;

    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private final AtomicBoolean posePending = new AtomicBoolean();
    private GLSurfaceView gl;
    private TextView status;
    private Button move, grip, record, reset, access, fine, wrist;
    private boolean pressing, freshTracking, foreground;
    private volatile boolean trackingEnabled, arFailed;
    private ARSession session;
    private boolean running;
    private String sessionId;
    private int texture, width, height;
    private long lastSend, lastLog;
    private String key;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        FrameLayout root = new FrameLayout(this);
        gl = new GLSurfaceView(this);
        gl.setEGLContextClientVersion(2);
        gl.setPreserveEGLContextOnPause(true);
        gl.setRenderer(this);
        root.addView(gl);

        LinearLayout panel = new LinearLayout(this);
        panel.setGravity(Gravity.CENTER_VERTICAL);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackgroundColor(BACKGROUND);
        panel.setPadding(dp(24), dp(28), dp(24), dp(28));
        root.addView(panel, new FrameLayout.LayoutParams(-1, -1));

        TextView title = new TextView(this);
        title.setText("Panda Teleop");
        title.setTextColor(TEXT);
        title.setTextSize(32);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        panel.addView(title);

        TextView help = new TextView(this);
        help.setText("Scan the room, then hold Move and move your hand. Release to hold the robot in place.");
        help.setTextColor(MUTED);
        help.setTextSize(16);
        help.setPadding(0, dp(8), 0, dp(24));
        panel.addView(help);

        status = new TextView(this);
        status.setTextColor(MINT);
        status.setTextSize(16);
        status.setMinHeight(dp(56));
        status.setText("Connecting over USB…");
        panel.addView(status);

        access = button("Allow camera access", SURFACE, TEXT);
        access.setOnClickListener(v -> requestPermissions(new String[]{Manifest.permission.CAMERA}, 1));
        add(panel, access, 54);

        move = button("Hold to move", MINT, BACKGROUND);
        move.setEnabled(false);
        move.setOnTouchListener((view, event) -> {
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN && freshTracking) {
                pressing = true;
                move.setPressed(true);
                move.setText("Release to hold");
                command("clutch", true);
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                release();
            }
            return true;
        });
        add(panel, move, 100);

        LinearLayout controls = new LinearLayout(this);
        controls.setOrientation(LinearLayout.HORIZONTAL);
        grip = button("Close gripper", SURFACE, TEXT);
        grip.setOnClickListener(v -> command("grip", false));
        controls.addView(grip, new LinearLayout.LayoutParams(0, dp(62), 1));
        record = button("Record demo", SURFACE, TEXT);
        record.setOnClickListener(v -> command("record", false));
        LinearLayout.LayoutParams recordSize = new LinearLayout.LayoutParams(0, dp(62), 1);
        recordSize.leftMargin = dp(8);
        controls.addView(record, recordSize);
        panel.addView(controls, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout modes = new LinearLayout(this);
        modes.setOrientation(LinearLayout.HORIZONTAL);
        fine = button("Fine: off", SURFACE, TEXT);
        fine.setOnClickListener(v -> command("fine", false));
        fine.setEnabled(false);
        modes.addView(fine, new LinearLayout.LayoutParams(0, dp(52), 1));
        wrist = button("Lock wrist", SURFACE, TEXT);
        wrist.setOnClickListener(v -> command("wrist_lock", false));
        wrist.setEnabled(false);
        LinearLayout.LayoutParams wristSize = new LinearLayout.LayoutParams(0, dp(52), 1);
        wristSize.leftMargin = dp(8);
        modes.addView(wrist, wristSize);
        panel.addView(modes, new LinearLayout.LayoutParams(-1, -2));

        reset = button("Reset scene", SURFACE, TEXT);
        reset.setOnClickListener(v -> {
            release();
            command("reset", false);
        });
        add(panel, reset, 55);
        grip.setEnabled(false);
        record.setEnabled(false);
        reset.setEnabled(false);
        updatePermission();
        setContentView(root);
    }

    private void add(LinearLayout panel, Button button, int height) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(height));
        params.bottomMargin = dp(8);
        panel.addView(button, params);
    }

    private Button button(String label, int background, int foregroundColor) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextColor(foregroundColor);
        button.setTextSize(16);
        button.setBackgroundTintList(ColorStateList.valueOf(background));
        return button;
    }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }

    private void updatePermission() {
        trackingEnabled = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
        access.setVisibility(trackingEnabled ? android.view.View.GONE : android.view.View.VISIBLE);
    }

    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] result) {
        super.onRequestPermissionsResult(code, permissions, result);
        updatePermission();
    }

    @Override protected void onResume() {
        super.onResume();
        foreground = true;
        updatePermission();
        gl.onResume();
    }

    @Override protected void onPause() {
        release();
        foreground = false;
        freshTracking = false;
        move.setEnabled(false);
        gl.queueEvent(() -> {
            if (running) {
                session.pause();
                running = false;
            }
        });
        gl.onPause();
        super.onPause();
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (!focused && move != null) release();
    }

    @Override protected void onDestroy() {
        network.shutdown();
        super.onDestroy();
    }

    private void release() {
        if (pressing) {
            pressing = false;
            move.setPressed(false);
            move.setText("Hold to move");
            command("clutch", false);
        }
    }

    @Override public void onSurfaceCreated(GL10 unused, EGLConfig config) {
        int[] names = new int[1];
        GLES20.glGenTextures(1, names, 0);
        texture = names[0];
        GLES20.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, texture);
        GLES20.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_LINEAR);
        GLES20.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES20.GL_TEXTURE_MAG_FILTER, GLES20.GL_LINEAR);
        GLES20.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES20.GL_TEXTURE_WRAP_S, GLES20.GL_CLAMP_TO_EDGE);
        GLES20.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES20.GL_TEXTURE_WRAP_T, GLES20.GL_CLAMP_TO_EDGE);
        if (session != null) session.setCameraTextureName(texture);
    }

    @Override public void onSurfaceChanged(GL10 unused, int w, int h) {
        width = w;
        height = h;
        GLES20.glViewport(0, 0, w, h);
        if (session != null) session.setDisplayGeometry(getDisplay().getRotation(), w, h);
    }

    @Override public void onDrawFrame(GL10 unused) {
        GLES20.glClearColor(.06f, .11f, .13f, 1f);
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
        if (width == 0) return;
        long now = SystemClock.elapsedRealtime();
        if (!trackingEnabled || arFailed) {
            if (now - lastSend >= 500) {
                lastSend = now;
                publish(null);
            }
            return;
        }
        try {
            if (session == null) {
                session = new ARSession(this);
                sessionId = UUID.randomUUID().toString();
                session.configure(new ARWorldTrackingConfig(session));
                session.setCameraTextureName(texture);
                session.setDisplayGeometry(getDisplay().getRotation(), width, height);
            }
            if (!running) {
                session.resume();
                running = true;
            }
            ARFrame frame = session.update();
            if (now - lastSend < 45) return;
            lastSend = now;
            ARCamera camera = frame.getCamera();
            JSONObject payload = new JSONObject().put("session", sessionId);
            boolean tracked = "TRACKING".equals(camera.getTrackingState().name());
            payload.put("tracked", tracked);
            if (tracked) {
                ARPose pose = camera.getDisplayOrientedPose();
                float[] position = new float[3], rotation = new float[4];
                pose.getTranslation(position, 0);
                pose.getRotationQuaternion(rotation, 0);
                payload.put("position", floats(position)).put("rotation_xyzw", floats(rotation));
            }
            if (now - lastLog > 1500) {
                lastLog = now;
                Log.i(TAG, "AR tracking=" + tracked);
            }
            publish(payload);
        } catch (Exception | LinkageError ex) {
            arFailed = true;
            Log.e(TAG, "Huawei AR Engine session failed", ex);
        }
    }

    private static JSONArray floats(float[] values) throws JSONException {
        JSONArray array = new JSONArray();
        for (float value : values) array.put((double) value);
        return array;
    }

    private void publish(JSONObject payload) {
        if (!posePending.compareAndSet(false, true)) return;
        network.execute(() -> {
            try {
                if (key == null) key = request("/native-config", null).getString("key");
                JSONObject state = payload == null ? request("/status", null) : request("/pose", payload);
                runOnUiThread(() -> show(state));
            } catch (IOException | JSONException error) {
                key = null;
                runOnUiThread(() -> show(null));
            } finally {
                posePending.set(false);
            }
        });
    }

    private void command(String type, boolean held) {
        if (network.isShutdown()) return;
        network.execute(() -> {
            try {
                if (key == null) return;
                JSONObject payload = new JSONObject().put("type", type);
                if ("clutch".equals(type)) payload.put("held", held);
                JSONObject state = request("/command", payload);
                runOnUiThread(() -> show(state));
            } catch (IOException | JSONException error) {
                key = null;
                runOnUiThread(() -> show(null));
            }
        });
    }

    private JSONObject request(String path, JSONObject payload) throws IOException, JSONException {
        HttpURLConnection http = (HttpURLConnection) new URL(USB + path).openConnection(java.net.Proxy.NO_PROXY);
        http.setConnectTimeout(350);
        http.setReadTimeout(350);
        http.setInstanceFollowRedirects(false);
        try {
            if (payload != null) {
                byte[] bytes = payload.toString().getBytes(StandardCharsets.UTF_8);
                http.setRequestMethod("POST");
                http.setDoOutput(true);
                http.setFixedLengthStreamingMode(bytes.length);
                http.setRequestProperty("Content-Type", "application/json");
                http.setRequestProperty("X-Controller-Key", key);
                try (OutputStream output = http.getOutputStream()) { output.write(bytes); }
            }
            if (http.getResponseCode() != 200) throw new IOException("USB controller HTTP " + http.getResponseCode());
            try (InputStream input = http.getInputStream(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                byte[] bytes = new byte[512];
                int count;
                while ((count = input.read(bytes)) != -1) output.write(bytes, 0, count);
                return new JSONObject(new String(output.toByteArray(), StandardCharsets.UTF_8));
            }
        } finally {
            http.disconnect();
        }
    }

    private void show(JSONObject state) {
        if (!foreground) return;
        boolean online = state != null;
        freshTracking = online && state.optBoolean("tracked");
        if (!freshTracking) release();
        move.setEnabled(freshTracking);
        grip.setEnabled(online);
        record.setEnabled(online);
        reset.setEnabled(online);
        fine.setEnabled(online && !pressing);
        wrist.setEnabled(online && !pressing);
        if (arFailed) status.setText("AR tracking failed. Close and reopen the app.");
        else if (!online) status.setText("Waiting for USB · start Panda Teleop on the PC");
        else if (!trackingEnabled) status.setText("USB connected · allow camera access");
        else if (!freshTracking) status.setText("USB connected · scan a well-lit part of the room");
        else if (state.optBoolean("success")) status.setText("Success · cube in tray");
        else status.setText(pressing && state.optBoolean("held") ? "Tracking · moving gripper" : "Tracking · ready");
        boolean closed = online && state.optBoolean("closed");
        boolean recording = online && state.optBoolean("recording");
        boolean precise = online && state.optBoolean("fine");
        boolean locked = online && state.optBoolean("wrist_lock");
        fine.setText(precise ? "Fine: on" : "Fine: off");
        wrist.setText(locked ? "Unlock wrist" : "Lock wrist");
        fine.setBackgroundTintList(ColorStateList.valueOf(precise ? 0xff426656 : SURFACE));
        wrist.setBackgroundTintList(ColorStateList.valueOf(locked ? 0xff426656 : SURFACE));
        grip.setText(closed ? "Open gripper" : "Close gripper");
        record.setText(recording ? "Save demo" : "Record demo");
        record.setBackgroundTintList(ColorStateList.valueOf(recording ? 0xff864839 : SURFACE));
    }
}
