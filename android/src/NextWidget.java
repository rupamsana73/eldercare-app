package app.mediguardian.reminders;

import android.app.*;
import android.appwidget.*;
import android.content.*;
import android.widget.RemoteViews;
import java.util.*;
import org.json.*;

public class NextWidget extends AppWidgetProvider {
    static List<String> keys(Context c,JSONObject all,long now){
        List<String> result=new ArrayList<>();
        Map<String,?> snapshot=Sync.state(c).getAll();
        if(!Sync.active(c))return result;
        for(Iterator<String> it=all.keys();it.hasNext();){
            String k=it.next();JSONObject item=all.optJSONObject(k);
            if(item!=null&&LocalDose.visible(item.optLong("at"),now,item.optBoolean("care"),snapshot.containsKey(Outbox.WAIT+k)||snapshot.containsKey(Outbox.REVIEW+k)))result.add(k);
        }
        result.sort(Comparator.comparingLong(k->all.optJSONObject(k).optLong("at")));
        return result;
    }
    static String time(Context c,long at){
        return android.text.format.DateFormat.getMediumDateFormat(c).format(new Date(at))+" · "+
          android.text.format.DateFormat.getTimeFormat(c).format(new Date(at));
    }
    static int res(Context c,String type,String name){return c.getResources().getIdentifier(name,type,c.getPackageName());}
    static void refresh(Context c){
        AppWidgetManager m=AppWidgetManager.getInstance(c);
        ComponentName provider=new ComponentName(c,NextWidget.class);
        if(m.getAppWidgetIds(provider).length==0)return;
        RemoteViews v=new RemoteViews(c.getPackageName(),res(c,"layout","next_dose"));
        long now=System.currentTimeMillis();
        JSONObject all=Dose.items(c);
        List<String> keys=keys(c,all,now);
        boolean ready=Sync.active(c)&&Sync.state(c).contains("checked");
        String title=DisplayPrefs.word(c,"Next medicine","পরের ওষুধ","अगली दवा");
        String name=ready?DisplayPrefs.word(c,"No upcoming reminder saved","আর রিমাইন্ডার সেভ নেই","कोई रिमाइंडर सहेजा नहीं है"):
            DisplayPrefs.word(c,"Open Mediguardian","Mediguardian খুলুন","Mediguardian खोलें");
        String info=DisplayPrefs.word(c,"View schedule","তালিকা দেখুন","सूची देखें");
        if(!keys.isEmpty()){
            JSONObject item=all.optJSONObject(keys.get(0));
            long stamp=item.optLong("at");
            if(stamp<=now)title=DisplayPrefs.word(c,"Check dose","ডোজ দেখুন","खुराक जाँचें");
            name=DisplayPrefs.privacy(c).title(item.optString("name"),DisplayPrefs.word(c,"Open schedule","সময়সূচি দেখুন","समय देखें"));
            info=time(c,stamp);
        }
        v.setTextViewText(res(c,"id","caption"),"Mediguardian  ·  "+title);
        v.setTextViewText(res(c,"id","medicine"),name);
        v.setTextViewText(res(c,"id","when_due"),info);
        v.setOnClickPendingIntent(res(c,"id","tile"),PendingIntent.getActivity(c,145,
           new Intent(c,ready?Offline.class:Home.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT));
        m.updateAppWidget(provider,v);
    }
    @Override public void onUpdate(Context c,AppWidgetManager m,int[] ids){refresh(c);Sync.update(c,null);}
}
