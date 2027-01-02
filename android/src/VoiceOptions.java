package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.media.AudioAttributes;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.*;
import android.widget.Toast;
import java.util.*;

final class VoiceOptions {
    static final String PREF="spokenLanguage";
    static final String[] CODES={"","bn","hi","en"};
    static final String NAMES="speakNames";
    static String language(Context c){
        return VoicePack.language(Sync.state(c).getString(PREF,null),DisplayPrefs.prefs(c).getString("lang","en"));
    }
    static boolean names(Context c){
        return VoicePack.names(Sync.state(c).getString(PREF,null),Sync.state(c).getBoolean(NAMES,true));
    }
    static AudioAttributes audio(){
        return new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
    }
    static boolean configure(TextToSpeech t,String lang){
        List<Voice> available=new ArrayList<>();
        Set<Voice> voices=t.getVoices();
        if(voices==null)return false;
        for(Voice v:voices){
            if(!VoiceRoute.eligible(lang,v.getLocale().getLanguage(),v.isNetworkConnectionRequired(),
              v.getFeatures()!=null&&v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)))continue;
            available.add(v);
        }
        available.sort((a,b)->Integer.compare(score(b),score(a)));
        for(Voice v:available){
            if(t.setVoice(v)==0&&t.setSpeechRate(.90f)==0&&t.setAudioAttributes(audio())==0)return true;
        }
        return false;
    }
    static int score(Voice v){
        return v.getQuality()+("IN".equals(v.getLocale().getCountry())?50:0);
    }
    final Home h;
    final Handler main=new Handler(Looper.getMainLooper());
    OfflineSpeech speech;
    android.media.MediaPlayer preview;
    android.widget.CheckBox named;
    boolean closed;
    void reset(){
        if(preview!=null){preview.release();preview=null;}
        if(speech!=null)speech.close();
        speech=null;
        main.removeCallbacksAndMessages(null);
    }
    int choice;
    static final String LONG="voiceFive";
    android.widget.CheckBox longer;
    AlertDialog dialog;
    String word(String en,String bn,String hi){return DisplayPrefs.word(h,en,bn,hi);}
    void sample(String lang){
        try{
            preview=new android.media.MediaPlayer();
            preview.setAudioAttributes(audio());
            preview.setDataSource(h,ReminderSound.bundled(h,VoicePack.clip(lang)));
            preview.setOnPreparedListener(p->{if(p==preview&&!closed)p.start();});
            preview.setOnCompletionListener(p->{if(p==preview)reset();});
            preview.setOnErrorListener((p,w,e)->{if(p==preview)reset();return true;});
            preview.prepareAsync();
        }catch(Exception error){reset();h.toast(word("Sample unavailable","নমুনা চালানো যায়নি","नमूना उपलब्ध नहीं है"));}
    }
    VoiceOptions(Home home){
        h=home;
        choice=Math.max(0,Arrays.asList(CODES).indexOf(language(h)));
        String off=word("Standard sound","আগের সাউন্ড","सामान्य ध्वनि");
        dialog=new AlertDialog.Builder(h)
          .setTitle(word("Voice reminders","ভয়েস রিমাইন্ডার","आवाज़ में रिमाइंडर"))
          .setSingleChoiceItems(new String[]{off,"বাংলা","हिन्दी","English"},choice,(d,i)->{
              reset();choice=i;named.setEnabled(i!=0);
          })
          .setPositiveButton(word("Save","সেভ করুন","सहेजें"),null)
          .setNeutralButton(word("Listen","শুনুন","सुनें"),null)
          .setNegativeButton(android.R.string.cancel,null).create();
        android.widget.TextView footer=new android.widget.TextView(h);
        footer.setText(word("Male voice included. Names use the phone’s offline voice when available, even while locked. Private reminders pause speech.",
          "পুরুষ কণ্ঠ অ্যাপেই আছে। ফোনে অফলাইন ভয়েস থাকলে লক অবস্থাতেও নাম বলা যাবে। গোপন রিমাইন্ডারে কণ্ঠ বন্ধ থাকে।",
          "पुरुष आवाज़ शामिल है। फ़ोन की ऑफ़लाइन आवाज़ उपलब्ध हो तो लॉक में भी नाम सुन सकते हैं। निजी रिमाइंडर में आवाज़ बंद है।"));
        int pad=(int)(20*h.getResources().getDisplayMetrics().density);
        footer.setPadding(pad,pad/2,pad,pad);
        longer=new android.widget.CheckBox(h);
        longer.setText(word("Repeat 5 times instead of 3","৩ বারের বদলে ৫ বার বলুন","3 की जगह 5 बार बोलें"));
        longer.setChecked(Sync.state(h).getBoolean(LONG,false));
        longer.setMinHeight(pad*3);
        android.widget.LinearLayout options=new android.widget.LinearLayout(h);
        options.setOrientation(android.widget.LinearLayout.VERTICAL);
        options.setPadding(pad/2,0,pad/2,0);
        named=new android.widget.CheckBox(h);
        named.setText(word("Read medicine names when available","সম্ভব হলে ওষুধের নাম বলুন","उपलब्ध होने पर दवा का नाम बोलें"));
        named.setChecked(names(h));
        named.setEnabled(choice!=0);
        named.setMinHeight(pad*3);
        named.setOnCheckedChangeListener((v,on)->reset());
        options.addView(named);
        options.addView(longer);options.addView(footer);
        dialog.getListView().addFooterView(options,null,false);
        dialog.setOnDismissListener(d->{closed=true;reset();});
        dialog.show();
        dialog.getButton(-3).setOnClickListener(v->apply(false));
        dialog.getButton(-1).setOnClickListener(v->apply(true));
    }
    void apply(boolean save){
        reset();
        String lang=CODES[choice];
        if(lang.isEmpty()){
            if(save)persist(lang);else ReminderSound.preview(h);
            return;
        }
        if(!save){
            SoundPolicy.State sound=ReminderSound.check(h,Alarm.VOICE);
            if(sound!=SoundPolicy.State.READY){
                h.toast(ReminderSound.label(h,sound));
                if(!h.getSystemService(NotificationManager.class).areNotificationsEnabled())h.notificationAction();
                else ReminderSound.settings(h,sound,Alarm.VOICE);
                return;
            }
        }
        if(save){persist(lang);return;}
        if(!named.isChecked()){sample(lang);return;}
        speech=new OfflineSpeech(h,lang,()->{
            if(closed||h.isFinishing()||h.isDestroyed()){reset();return;}
            TextToSpeech tts=speech.engine;
            Runnable failed=()->{
                if(speech!=null&&speech.engine==tts)speech.retry();
            };
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener(){
                public void onStart(String id){}
                public void onError(String id){main.post(failed);}
                public void onDone(String id){main.post(()->{
                    if(speech!=null&&speech.engine==tts)reset();
                });}
            });
            String sample=choice==1?"নমুনা":choice==2?"नमूना":"Sample";
            if(tts.speak(VoiceScript.line(lang,sample),TextToSpeech.QUEUE_FLUSH,null,"sample")!=0)main.post(failed);
            else main.postDelayed(failed,15000);
        },()->{
            if(closed||h.isDestroyed()||h.isFinishing())return;
            h.toast(word("Using built-in voice without names","নাম ছাড়া অ্যাপের কণ্ঠ বাজবে","बिना नाम के ऐप की आवाज़ चलेगी"));
            sample(lang);
        });
        speech.start();
    }
    void persist(String lang){
        if(!Sync.active(h)){h.notificationAction();if(!Sync.active(h))return;}
        h.stopService(new Intent(h,SpokenReminder.class));
        Sync.state(h).edit().putString(PREF,lang).putBoolean(NAMES,!lang.isEmpty()&&named.isChecked()).putBoolean(LONG,longer.isChecked()).apply();
        Alarm.channel(h);
        dialog.dismiss();
        Toast.makeText(h,word("Saved","সেভ হয়েছে","सहेजा गया"),Toast.LENGTH_SHORT).show();
        h.reminderLink();
        if(!h.notificationsAllowed()||!Alarm.exact(h)||ReminderSound.check(h,Alarm.doseChannel(h))!=SoundPolicy.State.READY)h.notificationAction();
    }
}
