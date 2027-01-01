package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.os.Build;
import java.util.*;
import org.json.JSONObject;

/** Separate channel so a family check-in never says "Take your medicine". */
final class CareAlerts {
    static final String CHANNEL="care_updates";
    static final int ID=4001;

    static void show(Context c,String key,String kind){
        SharedPreferences state=Sync.state(c);
        if(state.contains("notice:"+key))return;
        if(Build.VERSION.SDK_INT>=33 && c.checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0)return;
        NotificationManager manager=c.getSystemService(NotificationManager.class);
        if(!manager.areNotificationsEnabled())return;
        manager.createNotificationChannel(new NotificationChannel(CHANNEL,"Care updates",NotificationManager.IMPORTANCE_HIGH));
        String body="visit".equals(kind)?DisplayPrefs.word(c,"You have an upcoming appointment.","আপনার অ্যাপয়েন্টমেন্টের সময় এগিয়ে আসছে।","आपकी अपॉइंटमेंट का समय नज़दीक है।"):
            "family".equals(kind)?DisplayPrefs.word(c,"A dose is unconfirmed. Check your care circle.","একটি ডোজ নেওয়া হয়েছে কি না জানা যায়নি। কেয়ার সার্কেল দেখুন।","एक खुराक की पुष्टि बाकी है। अपना केयर सर्कल देखें।"):DisplayPrefs.word(c,"Check your medicine supply.","কতটা ওষুধ বাকি আছে দেখুন।","देखें कितनी दवा बची है।");
        PendingIntent open=PendingIntent.getActivity(c,ID,new Intent(c,Home.class).setAction("alerts"),PendingIntent.FLAG_IMMUTABLE);
        Notification n=new Notification.Builder(c,CHANNEL)
            .setSmallIcon(c.getResources().getIdentifier("notification_mark","drawable",c.getPackageName()))
            .setContentTitle("Mediguardian").setContentText(body).setStyle(new Notification.BigTextStyle().bigText(body))
            .setVisibility(Notification.VISIBILITY_PRIVATE).setContentIntent(open).setAutoCancel(true).build();
        manager.notify(key,ID,n);
        state.edit().putBoolean("notice:"+key,true).apply();
    }

    static void sync(Context c,JSONObject alerts){
        SharedPreferences state=Sync.state(c);
        for(String field:state.getAll().keySet()){
            if(!field.startsWith("notice:"))continue;
            String key=field.substring(7);
            if(alerts==null||!alerts.has(key)){
                c.getSystemService(NotificationManager.class).cancel(key,ID);
                state.edit().remove(field).apply();
            }
        }
        if(alerts!=null)for(Iterator<String> it=alerts.keys();it.hasNext();){
            String key=it.next();
            show(c,key,alerts.optString(key));
        }
    }
}
