package app.mediguardian.reminders;

import android.content.*;
import android.os.*;
import android.speech.tts.*;

/** One language per session. Keep the phone's preferred engine unchanged. */
final class OfflineSpeech {
    final Context context;
    final Handler main=new Handler(Looper.getMainLooper());
    final String language;
    final Runnable connected, unavailable;
    TextToSpeech engine;
    boolean google, ready, closed;
    int generation;
    String preferred;

    OfflineSpeech(Context c,String lang,Runnable connected,Runnable unavailable){
        context=c.getApplicationContext();
        language=lang;
        this.connected=connected;
        this.unavailable=unavailable;
    }
    void start(){
        if(closed)return;
        int attempt=++generation;
        try{
            TextToSpeech.OnInitListener listener=status->main.post(()->{
                if(closed||generation!=attempt||ready)return;
                try{
                    if(!google)preferred=engine.getDefaultEngine();
                    if(status==TextToSpeech.SUCCESS&&VoiceOptions.configure(engine,language)){
                        ready=true;
                        connected.run();
                        return;
                    }
                }catch(RuntimeException ignored){}
                retry();
            });
            engine=google?new TextToSpeech(context,listener,VoiceRoute.GOOGLE):
                new TextToSpeech(context,listener);
            main.postDelayed(()->{if(!closed&&generation==attempt&&!ready)retry();},6000);
        }catch(RuntimeException error){retry();}
    }
    boolean googleInstalled(){
        try{return context.getPackageManager().getApplicationInfo(VoiceRoute.GOOGLE,0).enabled;}
        catch(Exception missing){return false;}
    }
    void retry(){
        if(closed)return;
        release();
        if(VoiceRoute.retry(google,preferred,googleInstalled())){
            google=true;
            start();
        }else{
            closed=true;
            unavailable.run();
        }
    }
    void release(){
        generation++;
        ready=false;
        main.removeCallbacksAndMessages(null);
        TextToSpeech old=engine;
        engine=null;
        if(old!=null){
            try{old.stop();}catch(RuntimeException ignored){}
            try{old.shutdown();}catch(RuntimeException ignored){}
        }
    }
    void close(){closed=true;release();}
}
