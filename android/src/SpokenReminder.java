package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.media.*;
import android.os.*;
import android.speech.tts.*;
import java.util.*;
import org.json.JSONObject;

public final class SpokenReminder extends Service {
    static final String CHANNEL="voice_playback";
    static final int ID=7124;
    static SpokenReminder running;
    final Handler main=new Handler(Looper.getMainLooper());
    final LinkedHashSet<String> pending=new LinkedHashSet<>();
    AudioFocusRequest focus;
    PowerManager.WakeLock lock;
    TextToSpeech tts;
    String current,token,lang;
    int count,serial;
    boolean ready,finished;

    static boolean audible(Context c){
        NotificationManager m=c.getSystemService(NotificationManager.class);
        NotificationChannel channel=m.getNotificationChannel(Alarm.VOICE);
        AudioManager a=c.getSystemService(AudioManager.class);
        return m.areNotificationsEnabled() && channel!=null && channel.getImportance()>=3 &&
            channel.getSound()!=null && m.getCurrentInterruptionFilter()==NotificationManager.INTERRUPTION_FILTER_ALL &&
            a.getMode()==AudioManager.MODE_NORMAL && a.getStreamVolume(AudioManager.STREAM_ALARM)>0;
    }
    static void play(Context c,String key){
        try{
            if(!VoiceOptions.language(c).isEmpty()&&audible(c))
                c.startForegroundService(new Intent(c,SpokenReminder.class).putExtra("key",key));
        }catch(RuntimeException restricted){/* The dose notification is already posted. */}
    }
    static void remove(String key){
        new Handler(Looper.getMainLooper()).post(()->{
            SpokenReminder r=running;
            if(r==null||r.finished)return;
            r.pending.remove(key);
            if(key.equals(r.current)){
                r.token=null;r.current=null;
                if(r.tts!=null)r.tts.stop();
                r.next();
            }else if(r.pending.isEmpty()&&r.current==null)r.end();
        });
    }
    public IBinder onBind(Intent i){return null;}
    @Override public int onStartCommand(Intent i,int flags,int id){
        String key=i==null?null:i.getStringExtra("key");
        if(finished||key==null){stopSelf();return START_NOT_STICKY;}
        if(!key.equals(current))pending.add(key);
        if(running==this)return START_NOT_STICKY;
        running=this;
        try{
            NotificationManager m=getSystemService(NotificationManager.class);
            m.createNotificationChannel(new NotificationChannel(CHANNEL,"Voice playback",NotificationManager.IMPORTANCE_LOW));
            PendingIntent stop=PendingIntent.getBroadcast(this,0,new Intent(this,Dose.class).setAction("quiet"),PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder notice=new Notification.Builder(this,CHANNEL)
              .setSmallIcon(getResources().getIdentifier("notification_mark","drawable",getPackageName()))
              .setContentTitle("Mediguardian").setOngoing(true).setContentIntent(stop)
              .setContentText(DisplayPrefs.word(this,"Tap to stop voice","কথা থামাতে চাপুন","आवाज़ रोकने के लिए टैप करें"))
              ;
            if(Build.VERSION.SDK_INT>=31)notice.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
            startForeground(ID,notice.build());
            lang=VoiceOptions.language(this);
            if(lang.isEmpty()||!Sync.active(this)||!audible(this)){end();return START_NOT_STICKY;}
            lock=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"Mediguardian:voice");
            lock.acquire(240000);
            main.postDelayed(this::end,239000);
            main.postDelayed(()->{if(!ready)end();},9000);
            tts=new TextToSpeech(this,status->main.post(()->init(status)));
        }catch(RuntimeException ex){end();}
        return START_NOT_STICKY;
    }
    void init(int status){
        if(finished)return;
        try{
            if(status!=0||!VoiceOptions.configure(tts,lang)){end();return;}
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener(){
                public void onStart(String id){}
                public void onDone(String id){main.post(()->complete(id));}
                public void onError(String id){main.post(()->{if(id.equals(token))end();});}
            });
            ready=true;
            main.postDelayed(()->{
                if(finished)return;
                focus=new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                  .setAudioAttributes(VoiceOptions.audio()).setOnAudioFocusChangeListener(change->{if(change<0)end();},main).build();
                if(getSystemService(AudioManager.class).requestAudioFocus(focus)!=AudioManager.AUDIOFOCUS_REQUEST_GRANTED){end();return;}
                next();
            },650);
        }catch(RuntimeException unavailable){end();}
    }
    void complete(String id){
        if(!id.equals(token)||finished)return;
        token=null;
        if(++count>=VoiceScript.repeats(Sync.state(this).getBoolean(VoiceOptions.LONG,false)))current=null;
        if(current==null&&pending.isEmpty()){end();return;}
        int round=serial;
        main.postDelayed(()->{if(round==serial)next();},VoiceScript.GAP_MS);
    }
    void next(){
        if(finished||!ready||token!=null||focus==null)return;
        try{
            while(true){
                if(!Sync.active(this)||!lang.equals(VoiceOptions.language(this))||!audible(this)){end();return;}
                if(current==null){
                    if(pending.isEmpty()){end();return;}
                    current=pending.iterator().next();pending.remove(current);count=0;
                }
                JSONObject item=Dose.items(this).optJSONObject(current);
                if(item!=null&&!item.optBoolean("care")&&!item.optString("name").trim().isEmpty()
                  && !Sync.state(this).contains(Dose.NAP+current)&&System.currentTimeMillis()<item.optLong("at")+Dose.WINDOW){
                    token="speech"+(++serial);
                    if(tts.speak(VoiceScript.line(lang,item.optString("name")),TextToSpeech.QUEUE_FLUSH,null,token)!=0)end();
                    else{
                        String expected=token;
                        main.postDelayed(()->{if(expected.equals(token))end();},30000);
                    }
                    return;
                }
                current=null;
            }
        }catch(RuntimeException unavailable){end();}
    }
    void end(){
        if(finished)return;
        finished=true;
        if(running==this)running=null;
        main.removeCallbacksAndMessages(null);
        if(tts!=null){tts.stop();tts.shutdown();}
        if(focus!=null)getSystemService(AudioManager.class).abandonAudioFocusRequest(focus);
        if(lock!=null&&lock.isHeld())lock.release();
        stopForeground(true);stopSelf();
    }
    @Override public void onDestroy(){end();super.onDestroy();}
}
