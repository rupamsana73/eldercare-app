package app.mediguardian.reminders;

import android.app.job.*;
import android.content.*;
import android.os.*;
import android.widget.Toast;
import org.json.*;
import java.util.*;

final class Outbox {
    static final String WAIT="wait:", REVIEW="review:";
    static final int JOB=222;
    static boolean recorded(Context c,String k){
        return Sync.state(c).contains(WAIT+k)||Sync.state(c).contains(REVIEW+k);
    }
    static boolean pending(Context c){
        for(String k:Sync.state(c).getAll().keySet())if(k.startsWith(WAIT))return true;
        return false;
    }
    static void retry(Context c){
        if(!pending(c))return;
        JobScheduler jobs=c.getSystemService(JobScheduler.class);
        if(jobs.getPendingJob(JOB)==null)jobs.schedule(new JobInfo.Builder(JOB,new ComponentName(c,Sync.class))
          .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
    }
    static void take(Context c,String key){
        long now=System.currentTimeMillis();
        JSONObject item=Dose.items(c).optJSONObject(key);
        if(!Sync.active(c)||item==null||item.optBoolean("care")||recorded(c,key)
          ||!LocalDose.due(item.optLong("at"),now))return;
        try{item.put("saved",now);}catch(JSONException invalid){return;}
        if(!Sync.state(c).edit().putString(WAIT+key,item.toString()).commit()){
            Toast.makeText(c,"Could not save. Check your schedule.",Toast.LENGTH_LONG).show();return;
        }
        Dose.cancel(c,key);
        NextWidget.refresh(c);
        Toast.makeText(c,DisplayPrefs.word(c,"Saved on phone · Sync pending","ফোনে সেভ হয়েছে · সিঙ্ক বাকি","फ़ोन में सहेजा गया · सिंक बाकी"),Toast.LENGTH_SHORT).show();
        retry(c);
        Sync.update(c,null);
    }
    // Called only on Sync's single network executor. Never store cookies in the outbox.
    static void flush(Context c,String cookies){
        SharedPreferences p=Sync.state(c);
        for(Map.Entry<String,?> e:p.getAll().entrySet()){
            String k=e.getKey();
            if(!k.startsWith(WAIT)||!Sync.active(c)||!e.getValue().equals(p.getString(k,null)))continue;
            String key=k.substring(WAIT.length());
            long saved;
            try{saved=new JSONObject((String)e.getValue()).getLong("saved");}catch(JSONException invalid){continue;}
            int status=Dose.save(key,cookies,saved);
            if(status!=204&&!LocalDose.conflict(status))break;
            new Handler(Looper.getMainLooper()).post(()->{
                if(!Sync.active(c)||!e.getValue().equals(p.getString(k,null)))return;
                SharedPreferences.Editor editor=p.edit().remove(k);
                if(status==204){
                    JSONObject items=Dose.items(c);
                    items.remove(key);
                    editor.putString("items",items.toString());
                    try{
                        JSONObject completed=new JSONObject(p.getString("completed","{}"));
                        completed.put(key,new JSONObject((String)e.getValue()));
                        editor.putString("completed",completed.toString());
                    }catch(JSONException ignored){}
                }else editor.putString(REVIEW+key,(String)e.getValue());
                editor.apply();
                NextWidget.refresh(c);
                if(status==204)Home.refreshDashboard();
                else Toast.makeText(c,DisplayPrefs.word(c,"Check unsynced dose in Offline schedule","অফলাইন তালিকায় সিঙ্ক না হওয়া ডোজ দেখুন","ऑफ़लाइन सूची में खुराक जाँचें"),Toast.LENGTH_LONG).show();
            });
        }
    }
}
