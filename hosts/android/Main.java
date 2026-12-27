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
    private static volatile int lastChrome = 0;
    private BloodView view;

    private static void applyChrome(Main activity, BloodView target, int argb) {
        if (activity == null || target == null) return;
        activity.getWindow().getDecorView().setBackgroundColor(argb);
        if (target.getParent() instanceof FrameLayout parent) {
            parent.setBackgroundColor(argb);
        }
        int r = (argb >> 16) & 0xff;
        int g = (argb >> 8) & 0xff;
        int b = argb & 0xff;
        boolean lightBg = (0.2126 * r + 0.7152 * g + 0.0722 * b) > 128.0;
        target.setDarkStatusBarIcons(lightBg);
        if (Build.VERSION.SDK_INT >= 30) {
            android.view.WindowInsetsController controller = target.getWindowInsetsController();
            if (controller == null) controller = activity.getWindow().getInsetsController();
            if (controller != null) {
                int navMask = android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                controller.setSystemBarsAppearance(lightBg ? navMask : 0, navMask);
            }
        } else if (Build.VERSION.SDK_INT >= 26) {
            int vis = target.getSystemUiVisibility();
            int flag = android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            target.setSystemUiVisibility(lightBg ? (vis | flag) : (vis & ~flag));
        }
    }

    private static void chrome(int argb) {
        if (argb == lastChrome) return;
        lastChrome = argb;
        BloodView target = current.get();
        if (target != null) target.post(() -> {
            if (target.getContext() instanceof Main activity) {
                applyChrome(activity, target, argb);
            }
        });
    }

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
        int initialBg = dark ? 0xff191d23 : 0xfffffefa;
        lastChrome = initialBg;
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(initialBg);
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
        applyChrome(this, view, initialBg);
        view.setId(1);
        frame.addView(view);
        setContentView(frame);
        getWindow().getDecorView().post(() -> applyChrome(this, view, lastChrome));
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
