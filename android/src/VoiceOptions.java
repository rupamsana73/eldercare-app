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
    static String language(Context c){return Sync.state(c).getString(PREF,"");}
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
    boolean closed;
    void reset(){
        if(speech!=null)speech.close();
        speech=null;
        main.removeCallbacksAndMessages(null);
    }
    int choice;
    static final String LONG="voiceFive";
    android.widget.CheckBox longer;
    AlertDialog dialog;
    String word(String en,String bn,String hi){return DisplayPrefs.word(h,en,bn,hi);}
    void warn(){
        if(closed||h.isFinishing()||h.isDestroyed())return;
        new AlertDialog.Builder(h)
            .setTitle(word("Offline voice unavailable","অফলাইন ভয়েস পাওয়া যায়নি","ऑफ़लाइन आवाज़ नहीं मिली"))
            .setMessage(word("To hear names, install this language in Text-to-speech settings and reopen Voice reminders. Or use the standard sound without names.",
                "নাম শুনতে Text-to-speech সেটিংস থেকে এই ভাষা ইনস্টল করে আবার ভয়েস রিমাইন্ডার খুলুন। চাইলে নাম ছাড়া আগের সাউন্ড রাখুন।",
                "नाम सुनने के लिए Text-to-speech सेटिंग में यह भाषा इंस्टॉल करके फिर से आवाज़ में रिमाइंडर खोलें। या बिना नाम की सामान्य ध्वनि चुनें।"))
            .setPositiveButton(word("Voice packs","ভয়েস প্যাক","वॉइस पैक"),(d,i)->{
                dialog.dismiss();
                try{
                    h.startActivity(new Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA).setPackage(VoiceRoute.GOOGLE));
                    return;
                }catch(ActivityNotFoundException|SecurityException missing){}
                try{h.startActivity(new Intent("com.android.settings.TTS_SETTINGS"));}
                catch(ActivityNotFoundException|SecurityException missing){
                    h.external(new Intent(android.provider.Settings.ACTION_SETTINGS));
                }
            })
            .setNeutralButton(word("Use standard sound","আগের সাউন্ড রাখুন","सामान्य ध्वनि चुनें"),(d,i)->{
                choice=0;dialog.getListView().setItemChecked(0,true);apply(true);
            })
            .setNegativeButton(android.R.string.cancel,null).show();
    }
    VoiceOptions(Home home){
        h=home;
        choice=Math.max(0,Arrays.asList(CODES).indexOf(language(h)));
        String off=word("Standard sound","আগের সাউন্ড","सामान्य ध्वनि");
        dialog=new AlertDialog.Builder(h)
          .setTitle(word("Voice reminders","ভয়েস রিমাইন্ডার","आवाज़ में रिमाइंडर"))
          .setSingleChoiceItems(new String[]{off,"বাংলা","हिन्दी","English"},choice,(d,i)->{
              reset();choice=i;
          })
          .setPositiveButton(word("Save","সেভ করুন","सहेजें"),null)
          .setNeutralButton(word("Listen","শুনুন","सुनें"),null)
          .setNegativeButton(android.R.string.cancel,null).create();
        android.widget.TextView footer=new android.widget.TextView(h);
        footer.setText(word("Names may be heard even when locked. Listen uses a sample. If needed, the app tries Google’s offline voice.",
          "লক থাকলেও ওষুধের নাম বলা হবে। অন্যরাও শুনতে পাবেন। প্রয়োজনে Google-এর অফলাইন ভয়েস ব্যবহার হবে।",
          "लॉक होने पर भी दवा का नाम बोला जाएगा। दूसरे भी सुन सकते हैं। ज़रूरत पर Google की ऑफ़लाइन आवाज़ चलेगी।"));
        int pad=(int)(20*h.getResources().getDisplayMetrics().density);
        footer.setPadding(pad,pad/2,pad,pad);
        longer=new android.widget.CheckBox(h);
        longer.setText(word("Repeat 5 times instead of 3","৩ বারের বদলে ৫ বার বলুন","3 की जगह 5 बार बोलें"));
        longer.setChecked(Sync.state(h).getBoolean(LONG,false));
        longer.setMinHeight(pad*3);
        android.widget.LinearLayout options=new android.widget.LinearLayout(h);
        options.setOrientation(android.widget.LinearLayout.VERTICAL);
        options.setPadding(pad/2,0,pad/2,0);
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
        speech=new OfflineSpeech(h,lang,()->{
            if(closed||h.isFinishing()||h.isDestroyed()){reset();return;}
            if(save){persist(lang);return;}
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
        },this::warn);
        speech.start();
    }
    void persist(String lang){
        if(!Sync.active(h)){h.notificationAction();if(!Sync.active(h))return;}
        h.stopService(new Intent(h,SpokenReminder.class));
        Sync.state(h).edit().putString(PREF,lang).putBoolean(LONG,longer.isChecked()).apply();
        Alarm.channel(h);
        dialog.dismiss();
        Toast.makeText(h,word("Saved","সেভ হয়েছে","सहेजा गया"),Toast.LENGTH_SHORT).show();
        h.reminderLink();
        if(!h.notificationsAllowed()||!Alarm.exact(h)||ReminderSound.check(h,Alarm.doseChannel(h))!=SoundPolicy.State.READY)h.notificationAction();
    }
}
