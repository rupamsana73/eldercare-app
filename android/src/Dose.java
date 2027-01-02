package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.webkit.CookieManager;
import android.widget.Toast;
import java.net.URL;
import java.util.*;
import java.io.OutputStream;
import org.json.*;
import javax.net.ssl.HttpsURLConnection;

public class Dose extends BroadcastReceiver {
    static final int ID=3001;
    static final long WINDOW=4*3600000L, DELAY=600000L;
    static final String NAP="nap:";
    static JSONObject items(Context c){
        try{return new JSONObject(Sync.state(c).getString("items","{}"));}
        catch(JSONException e){return new JSONObject();}
    }
    static PendingIntent operation(Context c,String key,String action){
        Intent i=new Intent(c,Dose.class).setAction(action)
            .setData(new Uri.Builder().scheme("dose").authority("local").appendPath(key).build());
        return PendingIntent.getBroadcast(c,0,i,PendingIntent.FLAG_IMMUTABLE);
    }
    static void cancel(Context c,String key){
        SpokenReminder.remove(key);
        c.getSystemService(NotificationManager.class).cancel(key,ID);
        if(Sync.state(c).contains(NAP+key)){
            c.getSystemService(AlarmManager.class).cancel(operation(c,key,"wake"));
            Sync.state(c).edit().remove(NAP+key).apply();
        }
    }
    static void reconcile(Context c,JSONObject updated){
        JSONObject old=items(c);
        for(Iterator<String> it=old.keys();it.hasNext();){
            String key=it.next();
            if(!updated.has(key))cancel(c,key);
        }
    }
    static void arm(Context c,String key,long at){
        AlarmManager m=c.getSystemService(AlarmManager.class);
        PendingIntent pi=operation(c,key,"wake");
        if(Alarm.exact(c))try{m.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,at,pi);return;}
        catch(SecurityException ignored){}
        m.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,at,pi);
    }
    static void restore(Context c){
        for(String k:Sync.state(c).getAll().keySet())
            if(k.startsWith(NAP))arm(c,k.substring(NAP.length()),Sync.state(c).getLong(k,0));
    }
    static boolean due(Context c,long at){
        NextWidget.refresh(c);
        JSONObject all=items(c);
        boolean found=false;
        for(Iterator<String> it=all.keys();it.hasNext();){
            String key=it.next();
            JSONObject item=all.optJSONObject(key);
            if(item!=null&&item.optLong("at")==at){
                found=true;
                if(item.optBoolean("care")){CareAlerts.show(c,key,"visit");continue;}
                if(!Sync.state(c).contains(NAP+key))show(c,key,item,null);
            }
        }
        return found;
    }
    static void show(Context c,String key,JSONObject item,String error){
        show(c,key,item,error,false);
    }
    static void refreshPrivacy(Context c,boolean logout){
        NotificationManager manager=c.getSystemService(NotificationManager.class);
        JSONObject all=items(c);
        for(android.service.notification.StatusBarNotification active:manager.getActiveNotifications()){
            String key=active.getTag();
            if(active.getId()!=ID||key==null)continue;
            JSONObject item=all.optJSONObject(key);
            if(logout||item==null||Outbox.recorded(c,key)||item.optLong("at")+WINDOW<=System.currentTimeMillis())
                manager.cancel(key,ID);
            else show(c,key,item,null,true);
        }
    }
    static void show(Context c,String key,JSONObject item,String error,boolean refresh){
        long at=item.optLong("at");
        long left=at+WINDOW-System.currentTimeMillis();
        if(left<=0||Outbox.recorded(c,key))return;
        Alarm.channel(c);
        ReminderPrivacy policy=DisplayPrefs.privacy(c);
        String text=policy.text(item.optString("dose"),android.text.format.DateFormat.getTimeFormat(c).format(new Date(at)));
        String title=policy.title(item.optString("name"),DisplayPrefs.word(c,"Medicine reminder","ওষুধের রিমাইন্ডার","दवा का रिमाइंडर"));
        if(error!=null)text=error+" · "+text;
        PendingIntent open=PendingIntent.getActivity(c,0,new Intent(c,Home.class).setAction("dashboard"),PendingIntent.FLAG_IMMUTABLE);
        Notification.Action.Builder taken=new Notification.Action.Builder(android.R.drawable.checkbox_on_background,DisplayPrefs.word(c,"Taken","নিয়েছি","ले ली"),operation(c,key,"taken"));
        if(Build.VERSION.SDK_INT>=31)taken.setAuthenticationRequired(true);
        Notification.Builder n=new Notification.Builder(c,Alarm.doseChannel(c))
            .setSmallIcon(c.getResources().getIdentifier("notification_mark","drawable",c.getPackageName())).setColor(0xff7765B5).setVisibility(Notification.VISIBILITY_PRIVATE)
            .setCategory(Notification.CATEGORY_REMINDER).setTimeoutAfter(left)
            .setContentTitle(title).setContentText(text)
            .setStyle(new Notification.BigTextStyle().bigText(text)).setContentIntent(open)
            .setDeleteIntent(operation(c,key,"dismiss")).setAutoCancel(true).setOnlyAlertOnce(error!=null||refresh);
        if(policy.actions())n.addAction(taken.build());
        if(policy.actions()&&left>DELAY)n.addAction(new Notification.Action.Builder(android.R.drawable.ic_lock_idle_alarm,
            DisplayPrefs.word(c,"Snooze 10 min","১০ মিনিট পরে","10 मिनट बाद"),operation(c,key,"snooze")).build());
        c.getSystemService(NotificationManager.class).notify(key,ID,n.build());
        if(error==null&&!refresh){
            ReminderVibration.posted(c,Alarm.doseChannel(c),ID,key);
            SpokenReminder.play(c,key);
        }
    }
    static String cookie(String raw,String name){
        if(raw!=null)for(String p:raw.split(";")){
            String pair=p.trim();
            if(pair.startsWith(name+"="))return pair.substring(name.length()+1);
        }
        return "";
    }
    static int save(String key,String cookies,long saved){
        HttpsURLConnection conn=null;
        try{
            String token=cookie(cookies,"csrftoken");
            if(token.isEmpty())return 403;
            conn=(HttpsURLConnection)new URL(Sync.SITE+"/android/taken/").openConnection();
            conn.setInstanceFollowRedirects(false);conn.setConnectTimeout(2500);conn.setReadTimeout(4200);
            conn.setRequestMethod("POST");conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type","application/x-www-form-urlencoded");
            conn.setRequestProperty("Cookie",cookies);
            conn.setRequestProperty("Origin",Sync.SITE);
            conn.setRequestProperty("Referer",Sync.SITE+"/dashboard/");
            conn.setRequestProperty("X-CSRFToken",token);
            try(OutputStream out=conn.getOutputStream()){out.write(("key="+Uri.encode(key)+"&taken_ms="+saved).getBytes("UTF-8"));}
            return conn.getResponseCode();
        }catch(Exception offline){return 0;}
        finally{if(conn!=null)conn.disconnect();}
    }
    @Override public void onReceive(Context c,Intent i){
        if("quiet".equals(i.getAction())){c.stopService(new Intent(c,SpokenReminder.class));return;}
        if(i.getData()==null||!Sync.active(c))return;
        String key=i.getData().getLastPathSegment();
        if(!"wake".equals(i.getAction()))SpokenReminder.remove(key);
        if("dismiss".equals(i.getAction()))return;
        JSONObject item=items(c).optJSONObject(key);
        long now=System.currentTimeMillis();
        if(item==null||now>=item.optLong("at")+WINDOW){cancel(c,key);return;}
        if(!DisplayPrefs.privacy(c).actions()&&!"wake".equals(i.getAction()))return;
        switch(i.getAction()){
            case "wake":
                if(!Sync.state(c).contains(NAP+key))return;
                Sync.state(c).edit().remove(NAP+key).apply();
                show(c,key,item,null);return;
            case "snooze":
                if(now+DELAY>=item.optLong("at")+WINDOW){show(c,key,item,"Check dashboard");return;}
                Sync.state(c).edit().putLong(NAP+key,now+DELAY).apply();
                arm(c,key,now+DELAY);
                c.getSystemService(NotificationManager.class).cancel(key,ID);
                Toast.makeText(c,DisplayPrefs.word(c,"Snoozed for 10 minutes","১০ মিনিট পরে মনে করানো হবে","10 मिनट बाद याद दिलाएँगे"),Toast.LENGTH_SHORT).show();return;
            case "taken":
                if(c.getSystemService(KeyguardManager.class).isDeviceLocked()){
                    show(c,key,item,DisplayPrefs.word(c,"Unlock to mark taken","নিয়েছি বলতে ফোন আনলক করুন","दवा ली गई दर्ज करने के लिए फ़ोन अनलॉक करें"));return;
                }
                Outbox.take(c,key);
        }
    }
}
