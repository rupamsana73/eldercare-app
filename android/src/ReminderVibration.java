package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.media.*;
import android.os.*;
import android.provider.Settings;

/** Never change system settings or recreate an existing channel. */
final class ReminderVibration {
    private static long last = -1;
    static SoundPolicy.Vibration state(Context c,String channel){
        NotificationManager manager=c.getSystemService(NotificationManager.class);
        NotificationChannel ch=manager.getNotificationChannel(channel);
        Vibrator motor=c.getSystemService(Vibrator.class);
        AudioManager audio=c.getSystemService(AudioManager.class);
        return SoundPolicy.vibrationState(motor!=null&&motor.hasVibrator(),
            manager.areNotificationsEnabled()&&ch!=null&&ch.getImportance()>=NotificationManager.IMPORTANCE_DEFAULT,
            ch!=null&&ch.shouldVibrate(),manager.getCurrentInterruptionFilter()==NotificationManager.INTERRUPTION_FILTER_ALL,
            audio.getRingerMode()!=AudioManager.RINGER_MODE_SILENT,audio.getMode()==AudioManager.MODE_NORMAL);
    }

    // Request the same pattern with notification usage so device vibration settings still apply.
    // Coalesce simultaneous doses and only supplement an active, newly posted alert.
    static void posted(Context c,String channel,int id,String tag){
        try{
            long now=SystemClock.elapsedRealtime();
            if(!SoundPolicy.canPulse(state(c,channel),last,now))return;
            for(android.service.notification.StatusBarNotification n:c.getSystemService(NotificationManager.class).getActiveNotifications()){
                if(id!=n.getId()||!java.util.Objects.equals(tag,n.getTag())||
                    !channel.equals(n.getNotification().getChannelId()))continue;
                if(Build.VERSION.SDK_INT>=28&&n.getNotification().getGroup()!=null&&
                    n.getNotification().getGroupAlertBehavior()!=Notification.GROUP_ALERT_ALL)return;
                c.getSystemService(Vibrator.class).vibrate(VibrationEffect.createWaveform(SoundPolicy.vibration(),-1),
                    new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION).build());
                last=now;
                return;
            }
        }catch(RuntimeException ignored){/* Android still owns the channel vibration. */}
    }
    static void check(Home h){
        String channel=Alarm.doseChannel(h);
        String text;
        boolean system=false;
        SoundPolicy.Vibration result=state(h,channel);
        switch(result){
            case ABSENT:
                h.toast(DisplayPrefs.word(h,"No vibrator detected","ভাইব্রেটর পাওয়া যায়নি","वाइब्रेटर नहीं मिला"));return;
            case CHANNEL:
                text=DisplayPrefs.word(h,"Choose Alert and enable vibration for this category.",
                    "এই ক্যাটাগরিতে Alert বেছে ভাইব্রেশন চালু করুন।","इस श्रेणी में Alert और कंपन चालू करें।");break;
            case QUIET:
                system=true;
                text=DisplayPrefs.word(h,"Check Silent and Do Not Disturb settings. Try again after calls.",
                    "সাইলেন্ট ও Do Not Disturb দেখুন। কল শেষ হলে আবার চেষ্টা করুন।","साइलेंट और Do Not Disturb जाँचें। कॉल के बाद फिर कोशिश करें।");break;
            default:
                system=true;
                text=DisplayPrefs.word(h,"Test this category with a sample notification. If you feel nothing, check notification vibration intensity in Sounds and vibration.",
                    "নমুনা নোটিফিকেশন দিয়ে পরীক্ষা করুন। কাঁপুনি না হলে Sounds and vibration থেকে নোটিফিকেশনের ভাইব্রেশন বাড়ান।",
                    "नमूना सूचना से जाँचें। कंपन न हो तो Sounds and vibration में सूचना का कंपन बढ़ाएँ।");
        }
        boolean openSystem=system;
        AlertDialog.Builder dialog=new AlertDialog.Builder(h)
            .setTitle(DisplayPrefs.word(h,"Vibration check","ভাইব্রেশন পরীক্ষা","कंपन जाँच"))
            .setMessage(text).setNegativeButton(android.R.string.cancel,null)
            .setNeutralButton(DisplayPrefs.word(h,"Settings","সেটিংস","सेटिंग"),(d,i)->{
                if(!h.notificationsAllowed())h.notificationAction();
                else if(openSystem)h.external(new Intent(Settings.ACTION_SOUND_SETTINGS));
                else ReminderSound.settings(h,SoundPolicy.State.READY,channel);
            });
        if(result==SoundPolicy.Vibration.ALLOWED)
            dialog.setPositiveButton(DisplayPrefs.word(h,"Test","পরীক্ষা","जाँचें"),(d,i)->ReminderSound.sample(h,channel));
        dialog.show();
    }
}
