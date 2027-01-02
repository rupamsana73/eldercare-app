package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.util.*;
import org.json.*;

public class Offline extends Activity implements SharedPreferences.OnSharedPreferenceChangeListener {
    LinearLayout list;
    boolean dark;
    int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    String t(String a,String b,String h){return DisplayPrefs.word(this,a,b,h);}
    void surface(View v,int color){
        GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(18));v.setBackground(g);
        v.setPadding(dp(16),dp(12),dp(16),dp(12));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.bottomMargin=dp(12);v.setLayoutParams(lp);
    }
    void text(LinearLayout parent,String s,int size){
        TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setTextColor(dark?0xffede9fa:0xff35446a);
        if(size>=20)v.setTypeface(null,1);
        v.setPadding(0,0,0,dp(8));parent.addView(v);
    }
    void button(LinearLayout parent,String s,View.OnClickListener click){
        Button b=new Button(this);b.setText(s);b.setAllCaps(false);b.setTextSize(18);b.setMinHeight(dp(54));
        surface(b,0xff60509d);b.setTextColor(-1);b.setOnClickListener(click);parent.addView(b);
    }
    void card(JSONObject item,String key,String status,boolean due){
        LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.VERTICAL);
        surface(row,dark?0xff222740:0xffffffff);list.addView(row);
        text(row,item.optString("name"),21);
        text(row,item.optString("dose")+" · "+NextWidget.time(this,item.optLong("at")),17);
        if(status!=null)text(row,status,17);
        if(due)button(row,t("Taken","নিয়েছি","ले ली"),v->{
            if(!getSystemService(KeyguardManager.class).isDeviceLocked())Outbox.take(this,key);
            draw();
        });
    }
    void draw(){
        list.removeAllViews();
        text(list,"Mediguardian",16);
        text(list,t("Offline schedule","অফলাইন তালিকা","ऑफ़लाइन सूची"),26);
        SharedPreferences p=Sync.state(this);
        long checked=p.getLong("checked",0),now=System.currentTimeMillis();
        if(checked!=0)text(list,t("Last sync · ","শেষ সিঙ্ক · ","पिछला सिंक · ")+NextWidget.time(this,checked),16);
        button(list,t("Open dashboard","ড্যাশবোর্ড খুলুন","डैशबोर्ड खोलें"),v->{
            startActivity(new Intent(this,Home.class).setAction("dashboard"));finish();
        });
        if(!Sync.active(this)||checked==0){
            text(list,t("Connect and enable reminders first.","ইন্টারনেট চালু করে রিমাইন্ডার চালু করুন।","पहले इंटरनेट और रिमाइंडर चालू करें।"),18);return;
        }
        for(Map.Entry<String,?> e:p.getAll().entrySet()){
            boolean waiting=e.getKey().startsWith(Outbox.WAIT);
            if(!waiting&&!e.getKey().startsWith(Outbox.REVIEW))continue;
            try{
                JSONObject data=new JSONObject((String)e.getValue());
                String status=waiting?t("Taken · Waiting to sync","নিয়েছি · সিঙ্ক বাকি","ले ली · सिंक बाकी"):
                  t("Recorded on phone only. Check dashboard.","শুধু ফোনে সেভ হয়েছে। ড্যাশবোর্ড দেখুন।","सिर्फ़ फ़ोन में सहेजा गया। डैशबोर्ड देखें।");
                card(data,null,status+"\n"+NextWidget.time(this,data.getLong("saved")),false);
            }catch(JSONException ignored){}
        }
        JSONObject all=Dose.items(this);
        Calendar end=Calendar.getInstance();end.add(Calendar.DATE,1);end.set(Calendar.HOUR_OF_DAY,0);
        end.set(Calendar.MINUTE,0);end.set(Calendar.SECOND,0);end.set(Calendar.MILLISECOND,0);
        text(list,t("Today & recent doses","আজকের ও সাম্প্রতিক ডোজ","आज की और हाल की खुराकें"),20);
        int shown=0;
        for(String key:NextWidget.keys(this,all,now)){
            JSONObject item=all.optJSONObject(key);
            long at=item.optLong("at");
            if(at>=end.getTimeInMillis()){
                if(shown==0)card(item,key,t("Next reminder","পরের রিমাইন্ডার","अगला रिमाइंडर"),false);
                shown++;break;
            }
            card(item,key,null,LocalDose.due(at,now));shown++;
        }
        if(shown==0)text(list,t("No upcoming reminders saved. Connect to refresh.","সেভ করা আর রিমাইন্ডার নেই। ইন্টারনেট চালু করুন।","कोई रिमाइंडर नहीं है। इंटरनेट से जुड़ें।"),18);
    }
    final Runnable tick=new Runnable(){public void run(){draw();list.postDelayed(this,30000);}};
    public void onSharedPreferenceChanged(SharedPreferences p,String k){list.post(this::draw);}
    public void onCreate(Bundle b){
        super.onCreate(b);getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dark=DisplayPrefs.dark(this);
        ScrollView scroll=new ScrollView(this);scroll.setFitsSystemWindows(true);
        scroll.setBackgroundColor(dark?0xff111424:0xfff8f9fd);
        list=new LinearLayout(this);list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(20),dp(30),dp(20),dp(30));scroll.addView(list);setContentView(scroll);
    }
    public void onResume(){super.onResume();Sync.state(this).registerOnSharedPreferenceChangeListener(this);tick.run();Sync.update(this,null);}
    public void onPause(){Sync.state(this).unregisterOnSharedPreferenceChangeListener(this);list.removeCallbacks(tick);super.onPause();}
}
