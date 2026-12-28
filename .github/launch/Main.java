package app.notes;

import android.app.Activity;
import android.os.Bundle;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;

public class Main extends Activity implements SurfaceHolder.Callback {
    static void mark(String stage) { android.util.Log.i("OTrace", stage + " " + android.os.SystemClock.elapsedRealtimeNanos()); }
    static {
        android.util.Log.i("OTrace", "process " + android.os.Process.getStartElapsedRealtime()*1000000L);
        mark("load");
        System.loadLibrary("notes");
        mark("loaded");
    }
    static native void show(Surface s);
    boolean started;
    public void onCreate(Bundle state) {
        mark("activity");
        super.onCreate(state);
        mark("super");
        SurfaceView v = new SurfaceView(this);
        v.getHolder().addCallback(this);
        setContentView(v);
        mark("created");
    }
    public void surfaceCreated(SurfaceHolder h) {}
    public void surfaceDestroyed(SurfaceHolder h) {}
    public void surfaceChanged(SurfaceHolder h, int format, int w, int height) {
        if (started) return;
        started = true;
        mark("surface");
        new Thread(() -> show(h.getSurface())).start();
    }
}
