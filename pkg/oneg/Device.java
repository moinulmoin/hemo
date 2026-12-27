package app.notes;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.net.Uri;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;

public final class Device {
    private static volatile Activity active;

    public static void attach(Activity activity) { active = activity; }
    public static void detach(Activity activity) { if (active == activity) active = null; }

    private static int request(int op, String url, byte[] data, int[] length) throws Exception {
        HttpURLConnection c = (HttpURLConnection)new URL(url).openConnection();
        try {
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(15000);
            c.setReadTimeout(15000);
            c.setUseCaches(false);
            if (op == 10) {
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "text/plain; charset=utf-8");
                c.setFixedLengthStreamingMode(length[0]);
                try (OutputStream out = c.getOutputStream()) { out.write(data, 0, length[0]); }
            }
            int status = c.getResponseCode();
            if (status < 100 || status > 599) return -5;
            int n = 0;
            try (InputStream in = status >= 400 ? c.getErrorStream() : c.getInputStream()) {
                if (in != null) {
                    while (n < data.length) {
                        int count = in.read(data, n, data.length - n);
                        if (count < 0) break;
                        n += count;
                    }
                    if (n == data.length && in.read() >= 0) return -4;
                }
            }
            length[0] = n;
            return status * 100000 + 2 + n;
        } finally { c.disconnect(); }
    }

    public static int run(int op, byte[] key, byte[] data, int[] length) {
        String url = new String(key, StandardCharsets.UTF_8);
        try {
            if (op == 9 || op == 10) return request(op, url, data, length);
            Activity a = active;
            if (a == null) return -2;
            FutureTask<Integer> action = new FutureTask<>(() -> {
                if (a != active || a.isFinishing() || a.isDestroyed()) return -6;
                if (op == 13) {
                    a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                    return 1;
                }
                ClipboardManager clipboard = a.getSystemService(ClipboardManager.class);
                if (clipboard == null) return -2;
                if (op == 12) {
                    String text = new String(data, 0, length[0], StandardCharsets.UTF_8);
                    clipboard.setPrimaryClip(ClipData.newPlainText("text", text));
                    return 1;
                }
                if (op != 11) return -2;
                if (!a.hasWindowFocus()) return -6;
                ClipData clip = clipboard.getPrimaryClip();
                if (clip == null || clip.getItemCount() == 0) return -3;
                CharSequence text = clip.getItemAt(0).getText();
                if (text == null) return -3;
                byte[] bytes = text.toString().getBytes(StandardCharsets.UTF_8);
                if (bytes.length > data.length) return -4;
                System.arraycopy(bytes, 0, data, 0, bytes.length);
                length[0] = bytes.length;
                return 2 + bytes.length;
            });
            a.runOnUiThread(action);
            try { return action.get(5, TimeUnit.SECONDS); }
            finally { action.cancel(false); }
        } catch (java.net.MalformedURLException e) { return -7; }
        catch (SecurityException e) { return -6; }
        catch (Exception e) { return op <= 10 ? -5 : -1; }
    }
}
