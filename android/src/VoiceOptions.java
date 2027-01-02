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
        Voice best=null;
        Set<Voice> voices=t.getVoices();
        if(voices==null)return false;
        for(Voice v:voices){
            if(!lang.equals(v.getLocale().getLanguage())||v.isNetworkConnectionRequired()
              ||(v.getFeatures()!=null&&v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)))continue;
            if(best==null||score(v)>score(best))best=v;
        }
        return best!=null && t.setVoice(best)==0 && t.setSpeechRate(.90f)==0 && t.setAudioAttributes(audio())==0;
    }
    static int score(Voice v){
        return v.getQuality()+("IN".equals(v.getLocale().getCountry())?50:0);
    }
    final Home h;
    final Handler main=new Handler(Looper.getMainLooper());
    TextToSpeech tts;
    boolean ready,closed,initialized;
    int choice;
    static final String LONG="voiceFive";
    android.widget.CheckBox longer;
    AlertDialog dialog;
    String word(String en,String bn,String hi){return DisplayPrefs.word(h,en,bn,hi);}
    void warn(){
        Toast.makeText(h,word("Install an offline voice in Text-to-speech settings, then try again.",
        "ফোনের Text-to-speech সেটিংসে এই ভাষার অফলাইন ভয়েস ইনস্টল করুন।",
        "फ़ोन की Text-to-speech सेटिंग में इस भाषा की ऑफ़लाइन आवाज़ इंस्टॉल करें।"),Toast.LENGTH_LONG).show();
    }
    VoiceOptions(Home home){
        h=home;
        choice=Math.max(0,Arrays.asList(CODES).indexOf(language(h)));
        String off=word("Standard sound","আগের সাউন্ড","सामान्य ध्वनि");
        dialog=new AlertDialog.Builder(h)
          .setTitle(word("Voice reminders","ভয়েস রিমাইন্ডার","आवाज़ में रिमाइंडर"))
          .setSingleChoiceItems(new String[]{off,"বাংলা","हिन्दी","English"},choice,(d,i)->{
              choice=i;if(ready)tts.stop();
          })
          .setPositiveButton(word("Save","সেভ করুন","सहेजें"),null)
          .setNeutralButton(word("Listen","শুনুন","सुनें"),null)
          .setNegativeButton(android.R.string.cancel,null).create();
        android.widget.TextView footer=new android.widget.TextView(h);
        footer.setText(word("Names are spoken aloud, even when locked. Others may hear them. Listen uses a sample.",
          "লক থাকলেও ওষুধের নাম বলা হবে। অন্যরাও শুনতে পাবেন। শুনুন চাপলে নমুনা বাজবে।",
          "लॉक होने पर भी दवा का नाम बोला जाएगा। दूसरे भी सुन सकते हैं। सुनें से नमूना चलेगा।"));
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
        dialog.setOnDismissListener(d->{closed=true;if(tts!=null){tts.stop();tts.shutdown();}});
        dialog.show();
        dialog.getButton(-3).setOnClickListener(v->apply(false));
        dialog.getButton(-1).setOnClickListener(v->apply(true));
        try {
            tts=new TextToSpeech(h,status->main.post(()->{
                if(closed)return;
                initialized=true;ready=status==TextToSpeech.SUCCESS;
                if(!ready)warn();
            }));
        } catch(RuntimeException unavailable){warn();}
    }
    void apply(boolean save){
        String lang=CODES[choice];
        if(!lang.isEmpty()){
            try{
                if(ready)tts.stop();
                if(tts!=null&&!initialized){
                    Toast.makeText(h,word("Voice is loading. Try again shortly.","ভয়েস লোড হচ্ছে। একটু পরে চেষ্টা করুন।","आवाज़ लोड हो रही है। फिर कोशिश करें।"),Toast.LENGTH_SHORT).show();
                    return;
                }
                if(!ready||!configure(tts,lang)){warn();return;}
                if(!save){
                    SoundPolicy.State sound=ReminderSound.check(h,Alarm.VOICE);
                    if(sound!=SoundPolicy.State.READY){
                        h.toast(ReminderSound.label(h,sound));
                        if(!h.getSystemService(NotificationManager.class).areNotificationsEnabled())h.notificationAction();
                        else ReminderSound.settings(h,sound,Alarm.VOICE);
                        return;
                    }
                    String sample=choice==1?"নমুনা":choice==2?"नमूना":"Sample";
                    if(tts.speak(VoiceScript.line(lang,sample),TextToSpeech.QUEUE_FLUSH,null,"sample")!=0)warn();
                    return;
                }
            }catch(RuntimeException unavailable){warn();return;}
        }else if(!save){ReminderSound.preview(h);return;}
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
