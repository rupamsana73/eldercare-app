package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.graphics.drawable.GradientDrawable;
import android.net.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.time.*;
import java.time.format.DateTimeFormatter;
import java.util.*;
import org.json.*;

public class Offline extends Activity implements SharedPreferences.OnSharedPreferenceChangeListener {
    LinearLayout list;
    boolean dark,large,motion,visible,syncing,watching,failed;
    LocalDate selected;
    Locale locale;
    int offset;
    int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    String t(String a,String b,String h){return DisplayPrefs.word(this,a,b,h);}
    int ink(){return dark?0xffede9fa:0xff35446a;}
    int panel(){return dark?0xff222740:0xffffffff;}
    void surface(View v,int color){
        GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(20));v.setBackground(g);
        v.setPadding(dp(16),dp(14),dp(16),dp(14));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.bottomMargin=dp(12);v.setLayoutParams(lp);
    }
    TextView text(LinearLayout parent,String s,int size){
        TextView v=new TextView(this);v.setText(s);v.setTextSize(large?Math.max(size,19):size);v.setTextColor(ink());
        if(size>=20)v.setTypeface(null,1);
        v.setPadding(0,0,0,dp(7));parent.addView(v);return v;
    }
    LinearLayout box(){
        LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.VERTICAL);
        surface(row,panel());list.addView(row);return row;
    }
    void button(LinearLayout parent,String s,View.OnClickListener click){
        Button b=new Button(this);b.setText(s);b.setAllCaps(false);b.setTextSize(large?21:17);b.setMinHeight(dp(54));
        surface(b,0xff60509d);b.setTextColor(-1);b.setOnClickListener(click);parent.addView(b);
    }
    void card(JSONObject item,String key,String status,boolean due){
        LinearLayout row=box();
        long at=item.optLong("at");
        TextView time=text(row,NextWidget.time(this,at),16);
        time.setTextColor(dark?0xffcbbdff:0xff635099);time.setTypeface(null,1);
        text(row,item.optString("name"),22);
        if(!item.optString("dose").isEmpty())text(row,item.optString("dose"),17);
        if(status!=null)text(row,status,16);
        if(due)button(row,t("Taken","নিয়েছি","ले ली"),v->{
            if(!getSystemService(KeyguardManager.class).isDeviceLocked())Outbox.take(this,key);
        });
    }
    void days(LocalDate today,int count){
        HorizontalScrollView strip=new HorizontalScrollView(this);
        strip.setHorizontalScrollBarEnabled(false);
        LinearLayout dates=new LinearLayout(this);
        strip.addView(dates);list.addView(strip);
        DateTimeFormatter fmt=DateTimeFormatter.ofPattern("EEE\nd MMM",locale);
        for(int i=0;i<count;i++){
            LocalDate date=today.plusDays(i);
            boolean current=selected.equals(date);
            TextView day=new TextView(this);
            day.setText(i==0?t("Today","আজ","आज")+"\n"+date.getDayOfMonth():date.format(fmt));
            day.setGravity(Gravity.CENTER);day.setTextSize(large?19:16);day.setTypeface(null,1);
            day.setTextColor(current?-1:ink());day.setSelected(current);
            surface(day,current?0xff67549e:panel());
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,-2);
            lp.setMargins(0,dp(4),dp(8),dp(18));day.setLayoutParams(lp);
            day.setMinWidth(dp(76));day.setFocusable(true);
            day.setOnClickListener(v->{
                offset=strip.getScrollX();selected=date;draw();animateIn();
            });
            dates.addView(day);
        }
        strip.setOnScrollChangeListener((v,x,y,oldX,oldY)->offset=x);
        int restore=offset;strip.post(()->strip.scrollTo(restore,0));
    }
    void animateIn(){
        if(!motion)return;
        list.animate().cancel();list.setAlpha(.83f);list.setTranslationY(dp(7));
        list.animate().alpha(1f).translationY(0).setDuration(185).start();
    }
    void draw(){
        if(!visible)return;
        list.removeAllViews();
        SharedPreferences p=Sync.state(this);
        long checked=p.getLong("checked",0),now=System.currentTimeMillis();
        boolean online=Sync.online(this);
        ZoneId zone=ZoneId.systemDefault();
        LocalDate today=PlanWindow.day(now,zone);
        LocalDate last=p.contains("through")?PlanWindow.day(p.getLong("through",checked),zone):PlanWindow.day(checked,zone).plusDays(13);
        int count=PlanWindow.remaining(today,last);
        if(selected==null||selected.isBefore(today)||selected.isAfter(last)){selected=today;offset=0;}
        LinearLayout header=box();
        GradientDrawable bg=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff35446a,0xff6c58ab});
        bg.setCornerRadius(dp(22));header.setBackground(bg);
        String state=online?(syncing?t("Syncing…","সিঙ্ক হচ্ছে…","सिंक जारी…"):t("Online","অনলাইন","ऑनलाइन")):t("Offline","অফলাইন","ऑफ़लाइन");
        text(header,"Mediguardian   /   "+state,15).setTextColor(0xffede9fa);
        text(header,t("My schedule","আমার সময়সূচি","मेरी समय-सारणी"),26).setTextColor(-1);
        if(checked!=0)text(header,t("Last sync · ","শেষ সিঙ্ক · ","पिछला सिंक · ")+NextWidget.time(this,checked),15).setTextColor(-1);
        if(online)button(list,t("Open dashboard","ড্যাশবোর্ড খুলুন","डैशबोर्ड खोलें"),v->{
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
        if(failed&&online&&!syncing)text(list,t("Could not refresh · Showing saved data","সিঙ্ক হয়নি · সেভ করা তথ্য দেখাচ্ছে","सिंक नहीं हुआ · पुरानी सूची दिख रही है"),16);
        if(online&&!syncing&&(failed||Outbox.pending(this)))button(list,t("Retry sync","সিঙ্ক করুন","फिर सिंक करें"),v->refresh());
        if(count==0){
            text(list,t("Saved schedule expired. Connect to refresh.","তালিকার মেয়াদ শেষ। ইন্টারনেট চালু করুন।","सूची की अवधि समाप्त। इंटरनेट से जुड़ें।"),18);return;
        }
        days(today,count);
        JSONObject all=Dose.items(this);
        int shown=0;
        text(list,selected.equals(today)?t("Today & recent doses","আজকের ও সাম্প্রতিক ডোজ","आज की और हाल की खुराकें"):
            selected.format(DateTimeFormatter.ofPattern("d MMMM",locale)),20);
        for(String key:NextWidget.keys(this,all,now)){
            JSONObject item=all.optJSONObject(key);
            long at=item.optLong("at");
            if(!PlanWindow.include(at,now,selected,zone))continue;
            card(item,key,null,LocalDose.due(at,now));shown++;
        }
        if(shown==0)text(list,t("No pending reminders saved for this day.","এই দিনের জন্য সেভ করা কোনো রিমাইন্ডার বাকি নেই।","इस दिन के लिए कोई सहेजा रिमाइंडर बाकी नहीं है।"),17);
        try{
            JSONObject taken=new JSONObject(p.getString("completed","{}"));
            for(Iterator<String> it=taken.keys();it.hasNext();){
                String id=it.next();
                JSONObject item=taken.getJSONObject(id);
                if(!Outbox.recorded(this,id)&&PlanWindow.day(item.getLong("at"),zone).equals(selected))
                    card(item,null,t("✓ Taken · ","✓ নিয়েছি · ","✓ ले ली · ")+NextWidget.time(this,item.getLong("saved")),false);
            }
        }catch(JSONException ignored){}
    }
    void refresh(){
        if(!visible||syncing)return;
        if(!Sync.online(this)){draw();return;}
        long before=Sync.state(this).getLong("checked",0);
        syncing=true;draw();
        Sync.update(this,()->{
            syncing=false;
            failed=Sync.state(this).getLong("checked",0)==before;
            redraw();
        });
    }
    final Runnable render=this::draw;
    void redraw(){if(visible){list.removeCallbacks(render);list.postDelayed(render,65);}}
    final Runnable tick=new Runnable(){public void run(){redraw();list.postDelayed(this,60000-System.currentTimeMillis()%60000);}};
    final ConnectivityManager.NetworkCallback network=new ConnectivityManager.NetworkCallback(){
        public void onAvailable(Network n){runOnUiThread(()->refresh());}
        public void onLost(Network n){runOnUiThread(()->redraw());}
    };
    public void onSharedPreferenceChanged(SharedPreferences p,String k){redraw();}
    public void onCreate(Bundle b){
        super.onCreate(b);getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dark=DisplayPrefs.dark(this);large=DisplayPrefs.prefs(this).getBoolean("large",false);
        locale=Locale.forLanguageTag(DisplayPrefs.prefs(this).getString("lang","en"));
        motion=!large&&android.animation.ValueAnimator.areAnimatorsEnabled();
        ScrollView scroll=new ScrollView(this);scroll.setFitsSystemWindows(true);
        scroll.setBackgroundColor(dark?0xff111424:0xfff5f4fc);
        list=new LinearLayout(this);list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(18),dp(22),dp(18),dp(26));scroll.addView(list);setContentView(scroll);
    }
    public void onResume(){
        super.onResume();visible=true;
        Sync.state(this).registerOnSharedPreferenceChangeListener(this);
        draw();animateIn();list.postDelayed(tick,60000-System.currentTimeMillis()%60000);
        try{getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(network);watching=true;}
        catch(RuntimeException unavailable){refresh();}
    }
    public void onPause(){
        visible=false;
        if(watching){getSystemService(ConnectivityManager.class).unregisterNetworkCallback(network);watching=false;}
        Sync.state(this).unregisterOnSharedPreferenceChangeListener(this);
        list.removeCallbacks(tick);list.removeCallbacks(render);super.onPause();
    }
}
