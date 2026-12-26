package app.notes;

import android.app.Activity;
import android.content.res.Configuration;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import java.lang.ref.WeakReference;
import org.bloodlang.ui.BloodView;

public class Main extends Activity {
    static { System.loadLibrary("notes"); }
    private static native boolean files(String path, boolean dark);
    private static volatile WeakReference<BloodView> current = new WeakReference<>(null);
    private BloodView view;

    private static void preview(int amount) {
        BloodView target = current.get();
        if (target != null) target.post(() -> {
            float progress = Math.abs(amount) / 10000f;
            target.setScaleX(1f - progress * .06f);
            target.setScaleY(1f - progress * .06f);
            target.setTranslationX(target.getWidth() * .03f * amount / 10000f);
        });
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        Device.attach(this);
        boolean dark = (getResources().getConfiguration().uiMode &
                Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        if (!files(getFilesDir().getAbsolutePath(), dark)) throw new IllegalStateException("files directory");
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(dark ? 0xff191d23 : 0xfffffefa);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            frame.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets safe = insets.getInsets(WindowInsets.Type.systemBars() |
                        WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return insets;
            });
        } else frame.setFitsSystemWindows(true);
        view = new BloodView(this);
        current = new WeakReference<>(view);
        view.setDarkStatusBarIcons(!dark);
        view.setId(1);
        frame.addView(view);
        setContentView(frame);
        android.util.Log.i("NativeHost", "opened pid=" + android.os.Process.myPid()
                + " api=" + Build.VERSION.SDK_INT + " dark=" + dark);
    }

    @Override public void onResume() {
        super.onResume();
        view.post(() -> view.postEvent(1, new byte[0]));
    }

    @Override public void onPause() {
        view.postEvent(2, new byte[0]);
        super.onPause();
    }

    @Override public void onDestroy() {
        Device.detach(this);
        super.onDestroy();
    }
}
