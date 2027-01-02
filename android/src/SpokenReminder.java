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
    OfflineSpeech speech;
    MediaPlayer backupPlayer,recording;
    void stopRecording(){
        if(recording!=null){recording.release();recording=null;}
    }
    void recorded(String id){
        try{
            stopRecording();
            recording=new MediaPlayer();
            recording.setAudioAttributes(VoiceOptions.audio());
            recording.setDataSource(this,ReminderSound.bundled(this,VoicePack.clip(lang)));
            recording.setOnPreparedListener(player->{
                if(player!=recording||finished||!id.equals(token))return;
                if(!Sync.active(this)||DisplayPrefs.privacy(this).hidden||!audible(this)
                   ||Outbox.recorded(this,current)){end();return;}
                player.start();
            });
            recording.setOnCompletionListener(player->{
                if(player==recording){stopRecording();complete(id);}
            });
            recording.setOnErrorListener((player,w,e)->{if(player==recording)end();return true;});
            recording.prepareAsync();
            main.postDelayed(()->{if(id.equals(token))end();},12000);
        }catch(Exception unavailable){end();}
    }

    // Only the original 3-second bundled sound on older installations.
    // A user-selected ringtone, silent channel or muted device must stay as configured.
    static boolean legacy(Context c){
        if(Build.VERSION.SDK_INT>33)return false;
        AudioManager a=c.getSystemService(AudioManager.class);
        NotificationManager m=c.getSystemService(NotificationManager.class);
        NotificationChannel ch=m.getNotificationChannel(Alarm.CHANNEL);
        return SoundPolicy.backup(Build.VERSION.SDK_INT,ReminderSound.check(c,Alarm.CHANNEL),
            ch!=null && ReminderSound.bundled(c,"medicine").equals(ch.getSound()),
            a.getMode()==AudioManager.MODE_NORMAL && a.getRingerMode()==AudioManager.RINGER_MODE_NORMAL &&
            m.getCurrentInterruptionFilter()==NotificationManager.INTERRUPTION_FILTER_ALL,false);
    }
    void backup(){
        if(finished)return;
        try{
            if(!legacy(this)||!Sync.active(this)||!VoiceOptions.language(this).isEmpty()){end();return;}
            boolean posted=false;
            for(android.service.notification.StatusBarNotification n:getSystemService(NotificationManager.class).getActiveNotifications()){
                if(n.getId()==Dose.ID&&pending.contains(n.getTag())&&!Outbox.recorded(this,n.getTag()))posted=true;
            }
            if(!posted){end();return;}
            AudioManager audio=getSystemService(AudioManager.class);
            for(AudioPlaybackConfiguration p:audio.getActivePlaybackConfigurations()){
                int usage=p.getAudioAttributes().getUsage();
                if(usage==AudioAttributes.USAGE_ALARM||usage==AudioAttributes.USAGE_NOTIFICATION||
                   usage==AudioAttributes.USAGE_NOTIFICATION_EVENT){end();return;}
            }
            focus=new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(VoiceOptions.audio()).setOnAudioFocusChangeListener(change->{if(change<0)end();},main).build();
            if(audio.requestAudioFocus(focus)!=AudioManager.AUDIOFOCUS_REQUEST_GRANTED){end();return;}
            backupPlayer=new MediaPlayer();
            backupPlayer.setAudioAttributes(VoiceOptions.audio());
            backupPlayer.setDataSource(this,ReminderSound.bundled(this,"medicine"));
            backupPlayer.setOnCompletionListener(player->end());
            backupPlayer.setOnErrorListener((player,what,extra)->{end();return true;});
            backupPlayer.setOnPreparedListener(player->{
                if(!finished && legacy(this))player.start();else end();
            });
            backupPlayer.prepareAsync();
        }catch(Exception unavailable){end();}
    }
    String current,token,lang;
    int count,serial;
    boolean ready,finished;

    static boolean audible(Context c){
        return ReminderSound.check(c,Alarm.VOICE)==SoundPolicy.State.READY &&
            c.getSystemService(AudioManager.class).getMode()==AudioManager.MODE_NORMAL;
    }
    static void play(Context c,String key){
        if(!DisplayPrefs.privacy(c).allowPlayback(VoiceOptions.language(c)))return;
        try{
            if(VoiceOptions.language(c).isEmpty()?legacy(c):audible(c))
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
                r.stopRecording();
                if(r.tts!=null)r.tts.stop();
                r.next();
            }else if(r.pending.isEmpty()&&r.current==null)r.end();
        });
    }
    public IBinder onBind(Intent i){return null;}
    @Override public int onStartCommand(Intent i,int flags,int id){
        String key=i==null?null:i.getStringExtra("key");
        if(finished||key==null||!DisplayPrefs.privacy(this).allowPlayback(VoiceOptions.language(this))){stopSelf();return START_NOT_STICKY;}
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
            if(lang.isEmpty()){
                main.postDelayed(this::backup,750);
                main.postDelayed(this::end,6500);
                return START_NOT_STICKY;
            }
            if(!Sync.active(this)||!audible(this)){end();return START_NOT_STICKY;}
            lock=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"Mediguardian:voice");
            lock.acquire(240000);
            main.postDelayed(this::end,239000);
            if(VoiceOptions.names(this)){
                speech=new OfflineSpeech(this,lang,this::init,this::usePack);
                speech.start();
            }else usePack();
        }catch(RuntimeException ex){end();}
        return START_NOT_STICKY;
    }
    void retrySpeech(){
        if(finished)return;
        token=null;
        ready=false;
        tts=null;
        speech.retry();
    }
    void usePack(){
        if(finished)return;
        tts=null;
        beginPlayback();
    }
    void init(){
        if(finished)return;
        try{
            tts=speech.engine;
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener(){
                public void onStart(String id){}
                public void onDone(String id){main.post(()->complete(id));}
                public void onError(String id){main.post(()->{if(id.equals(token))retrySpeech();});}
            });
            beginPlayback();
        }catch(RuntimeException unavailable){retrySpeech();}
    }
    void beginPlayback(){
        try{
            ready=true;
            if(focus!=null){next();return;}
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
                if(!Sync.active(this)||DisplayPrefs.privacy(this).hidden||!lang.equals(VoiceOptions.language(this))||!audible(this)){end();return;}
                if(current==null){
                    if(pending.isEmpty()){end();return;}
                    current=pending.iterator().next();pending.remove(current);count=0;
                }
                JSONObject item=Dose.items(this).optJSONObject(current);
                if(item!=null&&!Outbox.recorded(this,current)&&!item.optBoolean("care")&&!item.optString("name").trim().isEmpty()
                  && !Sync.state(this).contains(Dose.NAP+current)&&System.currentTimeMillis()<item.optLong("at")+Dose.WINDOW){
                    token="speech"+(++serial);
                    if(tts==null){recorded(token);return;}
                    if(tts.speak(VoiceScript.line(lang,item.optString("name")),TextToSpeech.QUEUE_FLUSH,null,token)!=0)retrySpeech();
                    else{
                        String expected=token;
                        main.postDelayed(()->{if(expected.equals(token))retrySpeech();},30000);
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
        stopRecording();
        if(backupPlayer!=null){backupPlayer.release();backupPlayer=null;}
        if(speech!=null)speech.close();
        if(focus!=null)getSystemService(AudioManager.class).abandonAudioFocusRequest(focus);
        if(lock!=null&&lock.isHeld())lock.release();
        stopForeground(true);stopSelf();
    }
    @Override public void onDestroy(){end();super.onDestroy();}
}
