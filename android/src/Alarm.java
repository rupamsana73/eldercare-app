package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.media.AudioAttributes;
import android.net.Uri;
import android.os.Build;
import java.util.*;

public class Alarm extends BroadcastReceiver {
    static final String CHANNEL = "spoken_reminders_v1";
    static final String VOICE = "named_reminders_v1";
    static String doseChannel(Context c){
        return VoiceOptions.language(c).isEmpty()?CHANNEL:VOICE;
    }
    static final int TEST = 1500;

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("local_times", Context.MODE_PRIVATE);
    }

    static void channel(Context c) {
        NotificationManager nm=c.getSystemService(NotificationManager.class);
        // A channel belongs to the user after registration. Keep its ID and settings.
        if(nm.getNotificationChannel(CHANNEL)==null){
            NotificationChannel ch = new NotificationChannel(CHANNEL, "Medicine reminders",
                    NotificationManager.IMPORTANCE_HIGH);
            ch.setSound(ReminderSound.standard(c),
                    new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build());
            ch.enableVibration(true);
            ch.setVibrationPattern(SoundPolicy.vibration());
            nm.createNotificationChannel(ch);
        }
        if(nm.getNotificationChannel(VOICE)!=null)return;
        NotificationChannel voice=new NotificationChannel(VOICE,"Medicine names and voice",NotificationManager.IMPORTANCE_HIGH);
        voice.setSound(Uri.parse("android.resource://"+c.getPackageName()+"/raw/cue"),VoiceOptions.audio());
        voice.enableVibration(true);
        voice.setVibrationPattern(SoundPolicy.vibration());
        nm.createNotificationChannel(voice);
    }

    static boolean exact(Context c) {
        return Build.VERSION.SDK_INT < 31 || c.getSystemService(AlarmManager.class).canScheduleExactAlarms();
    }

    static PendingIntent intent(Context c, int minute) {
        return PendingIntent.getBroadcast(c, minute, new Intent(c, Alarm.class)
                .setAction("medicine").putExtra("minute", minute), PendingIntent.FLAG_IMMUTABLE);
    }

    static void schedule(Context c, int minute) {
        Calendar next = Calendar.getInstance();
        if (minute == TEST) next.add(Calendar.SECOND, 60);
        else {
            next.set(Calendar.HOUR_OF_DAY, minute / 60);
            next.set(Calendar.MINUTE, minute % 60);
            next.set(Calendar.SECOND, 0);
            next.set(Calendar.MILLISECOND, 0);
            if (next.getTimeInMillis() <= System.currentTimeMillis()) next.add(Calendar.DATE, 1);
        }
        AlarmManager mgr = c.getSystemService(AlarmManager.class);
        PendingIntent pi = intent(c, minute);
        if (exact(c)) {
            try {
                mgr.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next.getTimeInMillis(), pi);
                return;
            } catch (SecurityException revoked) { /* Permission changed while scheduling. */ }
        }
        mgr.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next.getTimeInMillis(), pi);
    }

    static void restore(Context c) {
        Sync.arm(c);
        Dose.restore(c);
        Outbox.retry(c);
        NextWidget.refresh(c);
        for (String k : prefs(c).getAll().keySet()) schedule(c, Integer.parseInt(k));
    }

    @Override public void onReceive(Context c, Intent i) {
        if ("remove-local".equals(i.getAction())) {
            int id=i.getIntExtra("minute",-1);
            if(id<0||id>=1440)return;
            prefs(c).edit().remove(String.valueOf(id)).apply();
            c.getSystemService(AlarmManager.class).cancel(intent(c,id));
            c.getSystemService(NotificationManager.class).cancel(id);
            return;
        }
        if (!"medicine".equals(i.getAction())) { restore(c); return; }
        int minute = i.getIntExtra("minute", -1);
        if (minute == Sync.DUE) {
            long at=Sync.state(c).getLong("armed",0);
            long age=System.currentTimeMillis()-at;
            if (!Sync.active(c) || age<0) return;
            Sync.arm(c);
            if (age>1800000L || Dose.due(c,at)) return;
        } else if (minute != TEST) {
            if (!prefs(c).contains(String.valueOf(minute))) return;
            schedule(c, minute);
        }
        channel(c);
        boolean test = minute == TEST;
        PendingIntent open = PendingIntent.getActivity(c, 0, new Intent(c, Home.class).setAction("dashboard"), PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder builder = new Notification.Builder(c, CHANNEL)
                .setSmallIcon(c.getResources().getIdentifier("notification_mark","drawable",c.getPackageName())).setColor(0xff7765B5)
                .setCategory(Notification.CATEGORY_REMINDER)
                .setContentTitle(test ? "Mediguardian • Test only" : "Medicine reminder")
                .setContentText(test ? "Sound and vibration test. No dose is due from this test." : "Check your schedule before taking your medicine.")
                .setContentIntent(open).setAutoCancel(true);
        if(minute>=0 && minute<1440){
            PendingIntent remove=PendingIntent.getBroadcast(c,minute,new Intent(c,Alarm.class)
                .setAction("remove-local").putExtra("minute",minute),PendingIntent.FLAG_IMMUTABLE);
            builder.addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel,
                "Stop this separate alarm",remove).build());
        }
        c.getSystemService(NotificationManager.class).notify(minute, builder.build());
        ReminderVibration.posted(c,CHANNEL,minute,null);
    }
}
