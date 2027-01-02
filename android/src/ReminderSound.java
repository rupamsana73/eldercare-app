package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.media.*;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

final class ReminderSound {
    static Uri bundled(Context c,String clip){
        return Uri.parse("android.resource://"+c.getPackageName()+"/raw/"+clip);
    }
    static boolean hasDefault(Context c,int type){
        try{return RingtoneManager.getActualDefaultRingtoneUri(c,type)!=null;}
        catch(RuntimeException unavailable){return false;}
    }
    static Uri standard(Context c){
        if(Build.VERSION.SDK_INT<=33 && SoundPolicy.useSystemTone(Build.VERSION.SDK_INT,
           hasDefault(c,RingtoneManager.TYPE_NOTIFICATION)))return Settings.System.DEFAULT_NOTIFICATION_URI;
        return bundled(c,"medicine");
    }
    static boolean hasSound(Context c,Uri uri){
        if(uri==null||Uri.EMPTY.equals(uri))return false;
        int type=RingtoneManager.getDefaultType(uri);
        return type<0||hasDefault(c,type);
    }
    static SoundPolicy.State check(Context c,String id){
        NotificationManager m=c.getSystemService(NotificationManager.class);
        NotificationChannel ch=m.getNotificationChannel(id);
        if(ch==null)return SoundPolicy.State.DISABLED;
        AudioManager audio=c.getSystemService(AudioManager.class);
        AudioAttributes attr=ch.getAudioAttributes();
        boolean alarm=attr!=null&&attr.getUsage()==AudioAttributes.USAGE_ALARM;
        int volume=audio.getStreamVolume(alarm?AudioManager.STREAM_ALARM:AudioManager.STREAM_NOTIFICATION);
        if(id.equals(Alarm.VOICE))volume=Math.min(volume,audio.getStreamVolume(AudioManager.STREAM_ALARM));
        int filter=m.getCurrentInterruptionFilter();
        boolean filtered=filter!=NotificationManager.INTERRUPTION_FILTER_ALL &&
           !(alarm&&filter==NotificationManager.INTERRUPTION_FILTER_ALARMS);
        return SoundPolicy.inspect(m.areNotificationsEnabled(),ch.getImportance(),hasSound(c,ch.getSound()),volume,filtered);
    }
    static String label(Context c,SoundPolicy.State state){
        switch(state){
            case SILENT:return DisplayPrefs.word(c,"Silent reminders · Choose sound","রিমাইন্ডার সাইলেন্ট · সাউন্ড বাছুন","रिमाइंडर साइलेंट है · आवाज़ चुनें");
            case MUTED:return DisplayPrefs.word(c,"Volume off · Adjust sound","ভলিউম বন্ধ · সাউন্ড বাড়ান","वॉल्यूम बंद है · आवाज़ बढ़ाएँ");
            case DND:return DisplayPrefs.word(c,"Do Not Disturb · Check settings","বিরক্ত করবেন না চালু · সেটিংস দেখুন","परेशान न करें चालू है · सेटिंग देखें");
            case DISABLED:return DisplayPrefs.word(c,"Turn on notifications","নোটিফিকেশন চালু করুন","सूचनाएँ चालू करें");
            default:return "";
        }
    }
    static void settings(Home h,SoundPolicy.State state,String channel){
        Intent target;
        if(state==SoundPolicy.State.MUTED)target=new Intent(Settings.ACTION_SOUND_SETTINGS);
        else if(state==SoundPolicy.State.DND)target=new Intent("android.settings.ZEN_MODE_SETTINGS");
        else target=new Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
            .putExtra(Settings.EXTRA_APP_PACKAGE,h.getPackageName()).putExtra(Settings.EXTRA_CHANNEL_ID,channel);
        try{h.startActivity(target);}
        catch(ActivityNotFoundException|SecurityException unsupported){
            h.external(state==SoundPolicy.State.DND?new Intent(Settings.ACTION_SOUND_SETTINGS):
              new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE,h.getPackageName()));
        }
    }

    static void preview(Home h){
        SoundPolicy.State s=check(h,Alarm.CHANNEL);
        if(s!=SoundPolicy.State.READY){
            h.toast(label(h,s));
            if(!h.getSystemService(NotificationManager.class).areNotificationsEnabled())h.notificationAction();
            else settings(h,s,Alarm.CHANNEL);
            return;
        }
        sample(h,Alarm.CHANNEL);
    }
    static void sample(Home h,String channel){
        Notification sample=new Notification.Builder(h,channel)
           .setCategory(Notification.CATEGORY_REMINDER)
           .setSmallIcon(h.getResources().getIdentifier("notification_mark","drawable",h.getPackageName()))
           .setContentTitle(DisplayPrefs.word(h,"Mediguardian · Sound check","Mediguardian · সাউন্ড পরীক্ষা","Mediguardian · आवाज़ की जाँच"))
           .setContentText(DisplayPrefs.word(h,"Test only. No medicine is due from this test.","শুধু পরীক্ষা। এটি ওষুধ নেওয়ার নির্দেশ নয়।","सिर्फ़ जाँच है। यह दवा लेने का निर्देश नहीं है।"))
           .setTimeoutAfter(9000).setAutoCancel(true).build();
        h.getSystemService(NotificationManager.class).notify(1560,sample);
        ReminderVibration.posted(h,channel,1560,null);
    }
}
