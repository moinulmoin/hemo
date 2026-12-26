package app.notes;

import android.app.Activity;
import android.os.Bundle;
import android.system.Os;
import android.widget.FrameLayout;
import org.bloodlang.ui.BloodView;

public class Main extends Activity {
    static { System.loadLibrary("notes"); }
    private BloodView view;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        try {
            Os.setenv("APP_FILES_DIR", getFilesDir().getAbsolutePath(), true);
        } catch (android.system.ErrnoException e) {
            throw new IllegalStateException(e);
        }
        FrameLayout frame = new FrameLayout(this);
        frame.setFitsSystemWindows(true);
        view = new BloodView(this);
        view.setId(1);
        frame.addView(view);
        setContentView(frame);
        android.util.Log.i("Notes", "opened pid=" + android.os.Process.myPid());
    }

    @Override public void onResume() {
        super.onResume();
        view.post(() -> view.postEvent(1, new byte[0]));
    }

    @Override public void onPause() {
        view.postEvent(2, new byte[0]);
        super.onPause();
    }
}
