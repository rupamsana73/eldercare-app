package app.mediguardian.reminders;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.CookieManager;

final class DisplayPrefs {
    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("display", Context.MODE_PRIVATE);
    }

    static ReminderPrivacy privacy(Context c){
        return new ReminderPrivacy(prefs(c).getBoolean("private_reminders",false));
    }

    static void sync(Context c) {
        String cookies = CookieManager.getInstance().getCookie(Sync.SITE + "/");
        if (cookies == null) return;
        SharedPreferences.Editor edit = prefs(c).edit();
        for (String entry : cookies.split(";")) {
            String s = entry.trim();
            if (s.matches("mg_lang=(en|bn|hi)")) edit.putString("lang", s.substring(8));
            if (s.matches("mg_large=[01]")) edit.putBoolean("large", s.endsWith("1"));
            if (s.matches("mg_tone=(dark|light)")) edit.putBoolean("dark", s.endsWith("dark"));
        }
        edit.apply();
    }

    static boolean dark(Context c) {
        return prefs(c).getBoolean("dark", false);
    }

    static String word(Context c, String en, String bn, String hi) {
        switch (prefs(c).getString("lang", "en")) {
            case "bn": return bn;
            case "hi": return hi;
            default: return en;
        }
    }
}
