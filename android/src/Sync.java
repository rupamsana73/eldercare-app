package app.mediguardian.reminders;

import android.app.*;
import android.app.job.*;
import android.content.*;
import android.os.*;
import android.webkit.CookieManager;
import org.json.*;
import java.io.*;
import java.net.URL;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import javax.net.ssl.HttpsURLConnection;

public class Sync extends JobService {
    static final String SITE="https://eldercare-medigurdian.vercel.app";
    static final int JOB=221, DUE=2000;
    static final ExecutorService queue=Executors.newSingleThreadExecutor();
    static SharedPreferences state(Context c) { return c.getSharedPreferences("sync",MODE_PRIVATE); }
    static boolean active(Context c) { return state(c).getBoolean("enabled",false); }
    static void enable(Context c,Runnable done) {
        state(c).edit().putBoolean("enabled",true).apply();
        c.getSystemService(JobScheduler.class).schedule(new JobInfo.Builder(JOB,new ComponentName(c,Sync.class))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(30*60*1000L).setPersisted(true).build());
        update(c,done);
    }
    static void clear(Context c) {
        if(Outbox.pending(c))android.widget.Toast.makeText(c,DisplayPrefs.word(c,
            "Signed out. Unsynced doses cleared. Check your records.",
            "লগ আউট হয়েছে। সিঙ্ক বাকি থাকা ডোজ মুছে গেছে। তালিকা মিলিয়ে নিন।",
            "साइन आउट हुआ। बिना सिंक की खुराकें हट गईं। रिकॉर्ड जाँचें।"),android.widget.Toast.LENGTH_LONG).show();
        CareAlerts.sync(c,null);
        Dose.reconcile(c,new JSONObject());
        state(c).edit().clear().apply();
        NextWidget.refresh(c);
        c.getSystemService(JobScheduler.class).cancel(Outbox.JOB);
        c.getSystemService(JobScheduler.class).cancel(JOB);
        c.getSystemService(AlarmManager.class).cancel(Alarm.intent(c,DUE));
        c.getSystemService(NotificationManager.class).cancel(DUE);
    }
    static long next(Context c) {
        try {
            JSONArray times=new JSONArray(state(c).getString("times","[]"));
            for(int j=0;j<times.length();j++) if(times.getLong(j)>System.currentTimeMillis()) return times.getLong(j);
        } catch(JSONException ignored) {}
        return 0;
    }
    static void arm(Context c) {
        long t=next(c);
        AlarmManager m=c.getSystemService(AlarmManager.class);
        PendingIntent pi=Alarm.intent(c,DUE);
        if(t==0 || !active(c)){m.cancel(pi);state(c).edit().remove("armed").apply();return;}
        state(c).edit().putLong("armed",t).apply();
        if(Alarm.exact(c)) try {m.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,t,pi);return;}
        catch(SecurityException ignored){}
        m.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,t,pi);
    }
    static void update(Context context,Runnable done) {
        Context c=context.getApplicationContext();
        if(!active(c)){if(done!=null) done.run();return;}
        String cookies=CookieManager.getInstance().getCookie(SITE+"/android/schedule/");
        if(cookies==null || !cookies.contains("sessionid=")){
            clear(c); if(done!=null) done.run();return;
        }
        queue.execute(()->{
            HttpsURLConnection conn=null;
            try {
                Outbox.flush(c,cookies);
                conn=(HttpsURLConnection)new URL(SITE+"/android/schedule/?actions=1&care=1").openConnection();
                conn.setInstanceFollowRedirects(false);
                conn.setRequestProperty("Cookie",cookies);
                conn.setConnectTimeout(15000);conn.setReadTimeout(30000);
                conn.setUseCaches(false);
                int status=conn.getResponseCode();
                StringBuilder data=new StringBuilder();
                if(status==200) try(BufferedReader br=new BufferedReader(new InputStreamReader(conn.getInputStream(),"UTF-8"))){
                    String s;
                    while((s=br.readLine())!=null) data.append(s);
                }
                JSONObject payload=status==200?new JSONObject(data.toString()):null;
                String times=payload==null?null:payload.getJSONArray("times").toString();
                JSONObject items=payload==null?null:payload.getJSONObject("items");
                new Handler(Looper.getMainLooper()).post(()->{
                    if(!active(c)||!cookies.equals(CookieManager.getInstance().getCookie(SITE+"/android/schedule/")))return;
                    if(status==401){clear(c);return;}
                    if(times!=null){
                        Dose.reconcile(c,items);
                        CareAlerts.sync(c,payload.optJSONObject("alerts"));
                        state(c).edit().putString("items",items.toString()).putString("times",times).putLong("checked",System.currentTimeMillis()).apply();
                        long previous=state(c).getLong("armed",0);
                        long age=System.currentTimeMillis()-previous;
                        if(age>=0 && age<1800000L)Dose.due(c,previous);
                        arm(c);
                        NextWidget.refresh(c);
                    }
                });
            } catch(Exception offline) { /* Keep the last valid snapshot. */ }
            finally{
                if(conn!=null)conn.disconnect();
                if(done!=null)new Handler(Looper.getMainLooper()).post(done);
            }
        });
    }
    public boolean onStartJob(JobParameters p){
        if(!active(this))return false;
        update(this,()->jobFinished(p,p.getJobId()==Outbox.JOB&&Outbox.pending(this)));return true;
    }
    public boolean onStopJob(JobParameters p){return true;}
}
