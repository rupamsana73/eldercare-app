package app.mediguardian.reminders;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.security.*;
import java.util.Locale;

public class Home extends Activity {
    WebView web;
    final Updates updates=new Updates(this);
    static java.lang.ref.WeakReference<Home> current=new java.lang.ref.WeakReference<>(null);
    static void refreshDashboard(){
        Home h=current.get();
        if(h!=null&&h.hasWindowFocus()&&!h.isDestroyed()&&h.web.getUrl()!=null&&h.web.getUrl().startsWith(h.dashboard))
            h.web.loadUrl(h.dashboard);
    }
    Launch launch;
    boolean fading, enabling;
    int navigation;
    boolean notificationsAllowed(){
        NotificationManager nm=getSystemService(NotificationManager.class);
        NotificationChannel ch=nm.getNotificationChannel(Alarm.doseChannel(this));
        return nm.areNotificationsEnabled() && ch!=null && ch.getImportance()!=NotificationManager.IMPORTANCE_NONE;
    }
    void activate(){
        if(!notificationsAllowed())return;
        enabling=false;
        getSharedPreferences("setup",0).edit().putBoolean("paused",false).apply();
        if(!Sync.active(this))Sync.enable(this,()->{
            if(isDestroyed())return;
            reminderLink();
            if(!Sync.active(this))toast("Sign in to sync reminders.");
            else if(Sync.state(this).getLong("checked",0)==0)toast("Waiting for a connection to sync reminders.");
        });
        reminderLink();
    }
    void notificationAction(){
        NotificationManager nm=getSystemService(NotificationManager.class);
        SharedPreferences prefs=getSharedPreferences("setup",0);
        if(!notificationsAllowed()){
            enabling=true;
            if(Build.VERSION.SDK_INT>=33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0
                && (!prefs.getBoolean("permissionAsked",false)||shouldShowRequestPermissionRationale("android.permission.POST_NOTIFICATIONS"))){
                prefs.edit().putBoolean("permissionAsked",true).apply();
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},43);
                return;
            }
            if(!nm.areNotificationsEnabled()){
                external(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE,getPackageName()));
                return;
            }
        } else if(!Sync.active(this)){
            activate();return;
        } else if(ReminderSound.check(this,Alarm.doseChannel(this))!=SoundPolicy.State.READY){
            ReminderSound.settings(this,ReminderSound.check(this,Alarm.doseChannel(this)),Alarm.doseChannel(this));
            return;
        } else if(!Alarm.exact(this)){
            external(new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM,Uri.parse("package:"+getPackageName())));
            return;
        }
        ReminderSound.settings(this,SoundPolicy.State.READY,Alarm.doseChannel(this));
    }
    void reveal(int page){
        if(page!=navigation || isDestroyed())return;
        if(launch==null)return;
        if(fading)return;
        long delay=launch.motion ? Math.max(0,850+launch.started-SystemClock.uptimeMillis()) : 0;
        launch.postDelayed(()->{
            if(page!=navigation||launch==null||fading||isDestroyed())return;
            fading=true;
            launch.animate().alpha(0).scaleX(launch.motion?1.035f:1f).scaleY(launch.motion?1.035f:1f)
                .setInterpolator(new android.view.animation.DecelerateInterpolator()).setDuration(launch.motion?300:0).withEndAction(()->{
                ((ViewGroup)launch.getParent()).removeView(launch);
                launch=null;
                updates.check(false);

            }).start();
        },delay);
    }
    String privacyLabel(){
        return DisplayPrefs.privacy(this).hidden?
            DisplayPrefs.word(this,"Private reminders · On","গোপন রিমাইন্ডার · চালু","निजी रिमाइंडर · चालू"):
            DisplayPrefs.word(this,"Private reminders · Off","গোপন রিমাইন্ডার · বন্ধ","निजी रिमाइंडर · बंद");
    }
    void changePrivacy(){
        boolean enable=!DisplayPrefs.privacy(this).hidden;
        new AlertDialog.Builder(this).setTitle(privacyLabel())
            .setMessage(DisplayPrefs.word(this,
                "On this phone, hide medicine names and doses in synced notifications and the widget. Pause spoken names. Open the app to mark doses. Browser alerts are separate.",
                "এই ফোনের সিঙ্ক করা নোটিফিকেশন ও উইজেটে ওষুধের নাম ও ডোজ লুকিয়ে রাখুন। নাম পড়া বন্ধ থাকবে। ডোজ নথিভুক্ত করতে অ্যাপ খুলুন। ব্রাউজারের অ্যালার্ট আলাদা।",
                "इस फ़ोन पर सिंक की गई सूचनाओं और विजेट में दवा का नाम और खुराक छिपाएँ। नाम नहीं बोला जाएगा। खुराक दर्ज करने के लिए ऐप खोलें। ब्राउज़र अलर्ट अलग हैं।"))
            .setNegativeButton(android.R.string.cancel,null)
            .setPositiveButton(enable?DisplayPrefs.word(this,"Turn on","চালু করুন","चालू करें"):
                DisplayPrefs.word(this,"Turn off","বন্ধ করুন","बंद करें"),(d,which)->{
                DisplayPrefs.prefs(this).edit().putBoolean("private_reminders",enable).apply();
                if(enable)stopService(new Intent(this,SpokenReminder.class));
                NextWidget.refresh(this);
                Dose.refreshPrivacy(this,false);
                reminderLink();
            }).show();
    }
    void reminderLink(){
        if(isDestroyed()||web.getUrl()==null||!local(Uri.parse(web.getUrl())))return;
        SoundPolicy.State sound=ReminderSound.check(this,Alarm.doseChannel(this));
        String label=!notificationsAllowed()||!Sync.active(this)?ReminderSound.label(this,SoundPolicy.State.DISABLED):
            sound!=SoundPolicy.State.READY?ReminderSound.label(this,sound):
            !Alarm.exact(this)?"Allow precise reminders":"Notifications on · Settings";
        String spoken=DisplayPrefs.word(this,"Voice reminders","ভয়েস রিমাইন্ডার","आवाज़ में रिमाइंडर");
        int installed;
        try {installed=getPackageManager().getPackageInfo(getPackageName(),0).versionCode;}
        catch(android.content.pm.PackageManager.NameNotFoundException unavailable){return;}
        web.evaluateJavascript("(function(){var a=document.getElementById('android-settings');"
            +"var privacy=document.getElementById('guardian-privacy'),caption="+org.json.JSONObject.quote(privacyLabel())+";"
            +"if(privacy)privacy.textContent=caption;"
            +"var logout=document.querySelector('form[data-confirm-kind=logout]');"
            +"if(logout){if(!logout.dataset.original)logout.dataset.original=logout.dataset.confirm;"
            +"logout.dataset.confirm="+Outbox.pending(this)+"?'Unsynced doses will be erased from this phone. Sign out anyway?':logout.dataset.original;}"
            +"var tip=document.getElementById('guardian-sound-tip'),summary=document.querySelector('.pulse-summary');"
            +"if(tip)tip.remove();"
            +"if(summary && "+(Sync.active(this)&&sound!=SoundPolicy.State.READY)+"){"
            +"tip=document.createElement('a');tip.id='guardian-sound-tip';tip.href='/android/phone-settings/';"
            +"tip.textContent='"+label+"  ›';tip.style.cssText='display:block;padding:14px 16px;margin:10px 0;border:1px solid #c89b55;border-radius:16px;text-decoration:none;font-weight:600;color:inherit';summary.before(tip);}"
            +"if(a){a.textContent='"+label+"';return;}"
            +"var bar=document.querySelector('#notice-center .notice-bar');"
            +"var head=location.pathname==='/notifications/' && document.querySelector('.mg-card-header');"
            +"if(!bar&&!head)return;a=document.createElement('a');a.id='android-settings';"
            +"a.href='/android/phone-settings/';a.textContent='"+label+"';"
            +"a.style.cssText='display:block;padding:14px 12px;background:#7765B5;color:white;font-weight:600;border-radius:15px;text-decoration:none;text-align:center;margin:14px 0;box-shadow:0 4px 12px #7765B523';"
            +"(bar||head).after(a);var link=document.createElement('a');link.href='/android/check-update/';"
            +"link.textContent='Check for updates';link.style.cssText='display:block;text-align:center;padding:12px;color:#59488F;font-weight:600';"
            +"link.id='guardian-updates';var badge=document.createElement('span');badge.textContent='V"+installed+"';"
            +"badge.setAttribute('aria-label','Installed version "+installed+"');link.appendChild(badge);a.after(link);"
            +"var voice=document.createElement('a');voice.href='/android/voice-options/';voice.id='guardian-voice';"
            +"voice.textContent='"+spoken+"  ›';voice.style.cssText='display:block;text-align:center;padding:14px 8px;font-weight:600;border:1px solid #9989ce;border-radius:15px;color:inherit;text-decoration:none';a.after(voice);"
            +"var offline=voice.cloneNode(false);offline.id='guardian-offline';offline.href='/android/offline/';offline.style.marginTop='10px';"
            +"offline.textContent='"+DisplayPrefs.word(this,"Offline schedule","অফলাইন তালিকা","ऑफ़लाइन सूची")+"  ›';voice.after(offline);"
            +"privacy=offline.cloneNode(false);privacy.id='guardian-privacy';privacy.href='/android/privacy/';"
            +"privacy.textContent=caption;offline.after(privacy);"
            +"var vibration=offline.cloneNode(false);vibration.id='guardian-vibration';vibration.href='/android/vibration/';"
            +"vibration.textContent='"+DisplayPrefs.word(this,"Vibration check","ভাইব্রেশন পরীক্ষা","कंपन जाँच")+"  ›';privacy.after(vibration)})()",null);
    }
    ValueCallback<Uri[]> upload;
    GeolocationPermissions.Callback location;
    String origin;
    boolean reset;
    String pendingForm;
    String dashboard=Sync.SITE+"/dashboard/";
    boolean local(Uri u){
        return "https".equals(u.getScheme()) && "eldercare-medigurdian.vercel.app".equals(u.getEncodedAuthority());
    }
    void toast(String s){ Toast.makeText(this,s,Toast.LENGTH_LONG).show(); }
    void external(Intent i){
        try { startActivity(i); } catch(ActivityNotFoundException e){toast("No compatible app found.");}
    }
    String hex(byte[] bytes){
        StringBuilder s=new StringBuilder();
        for(byte b:bytes)s.append(String.format(Locale.US,"%02x",b&255));
        return s.toString();
    }
    void signIn(){
        try {
            byte[] random=new byte[32];new SecureRandom().nextBytes(random);
            String verifier=hex(random);
            String digest=hex(MessageDigest.getInstance("SHA-256").digest(verifier.getBytes("UTF-8")));
            getSharedPreferences("handoff",0).edit().putString("proof",verifier)
                .putLong("start",System.currentTimeMillis()).apply();
            CookieManager.getInstance().flush();
            Uri login=Uri.parse(Sync.SITE+"/accounts/google/login/").buildUpon()
                .appendQueryParameter("auth_params","prompt=select_account")
                .appendQueryParameter("next","/android/sign-in/"+digest+"/?auto=1").build();
            Intent tab=new Intent(Intent.ACTION_VIEW,login);
            Bundle extras=new Bundle();
            extras.putBinder("android.support.customtabs.extra.SESSION",null);
            tab.putExtras(extras);
            tab.putExtra("android.support.customtabs.extra.TOOLBAR_COLOR",0xff7765B5);
            external(tab);
        } catch(Exception e){toast("Please try signing in again.");}
    }
    boolean finishLogin(Intent intent){
        Uri u=intent.getData();
        if(u==null || !u.toString().matches("mediguardian://signin/[a-z0-9]{32}"))return false;
        SharedPreferences p=getSharedPreferences("handoff",0);
        String proof=p.getString("proof","");
        long age=System.currentTimeMillis()-p.getLong("start",0);
        p.edit().clear().apply();
        if(proof.isEmpty()||age<0||age>900000){
            toast("Please start Google sign-in again from this app.");return false;
        }
        // Submit from the actual HTTPS sign-in page so Django gets its normal
        // first-party CSRF field and Origin. Both inserted values are alphanumeric.
        pendingForm="(function(){if(location.origin!=='"+Sync.SITE+"' || location.pathname!=='/accounts/login/')return;"
            +"var t=document.querySelector('input[name=csrfmiddlewaretoken]');if(!t)return;"
            +"var f=document.createElement('form');f.method='POST';f.action='/android/exchange/';"
            +"function add(k,v){var i=document.createElement('input');i.type='hidden';i.name=k;i.value=v;f.appendChild(i)}"
            +"add('csrfmiddlewaretoken',t.value);add('verifier','"+proof+"');add('code','"+u.getLastPathSegment()+"');"
            +"document.body.appendChild(f);f.submit()})()";
        web.loadUrl(Sync.SITE+"/accounts/login/?android_return=1");
        return true;
    }
    @Override protected void onNewIntent(Intent i){
        super.onNewIntent(i);
        if("alerts".equals(i.getAction())){web.loadUrl(Sync.SITE+"/notifications/");return;}
        if(!finishLogin(i)&&"dashboard".equals(i.getAction()))web.loadUrl(dashboard);
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        Alarm.channel(this);
        DisplayPrefs.sync(this);
        FrameLayout root=new FrameLayout(this);
        root.setFitsSystemWindows(true);
        root.setBackgroundColor(DisplayPrefs.dark(this)?0xff111424:Color.WHITE);
        StringBuilder design=new StringBuilder();
        try(java.io.BufferedReader reader=new java.io.BufferedReader(new java.io.InputStreamReader(
            getResources().openRawResource(getResources().getIdentifier("guardian_ui","raw",getPackageName())),"UTF-8"))){
            String line;
            while((line=reader.readLine())!=null)design.append(line).append((char)10);
        }catch(java.io.IOException ignored){design.setLength(0);}
        web=new WebView(this);
        web.setBackgroundColor(DisplayPrefs.dark(this)?0xff111424:0xffF8F9FD);
        current=new java.lang.ref.WeakReference<>(this);
        root.addView(web,-1,-1);
        launch=new Launch(this);
        root.addView(launch,-1,-1);
        setContentView(root);
        // Keep the app usable even if the network stalls before the first frame.
        Button retry=new Button(this, null, android.R.attr.borderlessButtonStyle);
        retry.setText(Sync.active(this)&&Sync.state(this).contains("checked")?
            DisplayPrefs.word(this,"Open saved schedule","সেভ করা তালিকা খুলুন","सहेजी सूची खोलें"):"Taking longer than usual · Retry");
        retry.setAllCaps(false);
        retry.setTextColor(DisplayPrefs.dark(this)?0xffede9fa:0xff59488F);
        retry.setVisibility(View.GONE);
        FrameLayout.LayoutParams placement=new FrameLayout.LayoutParams(-2,-2,Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);
        placement.bottomMargin=(int)(24*getResources().getDisplayMetrics().density);
        root.addView(retry,placement);
        Runnable offerRetry=()->{if(launch!=null&&!fading&&!isFinishing())retry.setVisibility(View.VISIBLE);};
        retry.setOnClickListener(v->{
            retry.setVisibility(View.GONE);
            if(Sync.active(this)&&Sync.state(this).contains("checked"))startActivity(new Intent(this,Offline.class));
            else web.loadUrl(dashboard);
        });
        launch.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener(){
            public void onViewAttachedToWindow(View v){}
            public void onViewDetachedFromWindow(View v){retry.removeCallbacks(offerRetry);retry.setVisibility(View.GONE);}
        });
        WebSettings s=web.getSettings();
        s.setUserAgentString(s.getUserAgentString()+" MediguardianUpdater/1");
        s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest req){
                Uri uri=req.getUrl();
                if(!req.isForMainFrame())return !local(uri);
                if(local(uri)){
                    if("/android/check-update/".equals(uri.getPath())){
                        if(req.hasGesture()){
                            w.evaluateJavascript("document.getElementById('notice-center')?.close()",null);
                            updates.check(true);
                        }
                        return true;
                    }
                    if("/android/offline/".equals(uri.getPath())){
                        if(req.hasGesture())startActivity(new Intent(Home.this,Offline.class));
                        return true;
                    }
                    if("/android/vibration/".equals(uri.getPath())){
                        if(req.hasGesture())ReminderVibration.check(Home.this);
                        return true;
                    }
                    if("/android/privacy/".equals(uri.getPath())){
                        if(req.hasGesture())changePrivacy();
                        return true;
                    }
                    if("/android/voice-options/".equals(uri.getPath())){
                        if(req.hasGesture()){DisplayPrefs.sync(Home.this);new VoiceOptions(Home.this);}
                        return true;
                    }
                    if("/android/phone-settings/".equals(uri.getPath())){
                        if(req.hasGesture())notificationAction();
                        return true;
                    }

                    if(uri.getPath().startsWith("/accounts/google/login")){signIn();return true;}
                    return false;
                }
                String scheme=uri.getScheme();
                if("tel".equals(scheme))external(new Intent(Intent.ACTION_DIAL,uri));
                else if("https".equals(scheme)||"mailto".equals(scheme)||"geo".equals(scheme)||"sms".equals(scheme))
                    external(new Intent(Intent.ACTION_VIEW,uri));
                return true;
            }
            @Override public void onPageStarted(WebView w,String url,android.graphics.Bitmap icon){
                navigation++;
                if(launch!=null){
                    retry.removeCallbacks(offerRetry);
                    retry.postDelayed(offerRetry,Sync.state(Home.this).contains("checked")?4000:12000);
                }

                if(local(Uri.parse(url))&&Uri.parse(url).getPath().endsWith("/logout/"))reset=true;
            }
            @Override public void onPageCommitVisible(WebView w,String url){
                if(local(Uri.parse(url)))w.evaluateJavascript(design.toString(),null);
            }
            @Override public void onPageFinished(WebView w,String url){
                Uri u=Uri.parse(url);
                if(!local(u))return;
                DisplayPrefs.sync(Home.this);
                root.setBackgroundColor(DisplayPrefs.dark(Home.this)?0xff111424:Color.WHITE);
                if(pendingForm!=null && "/accounts/login/".equals(u.getPath()) && "1".equals(u.getQueryParameter("android_return"))){
                    String script=pendingForm;pendingForm=null;reset=true;
                    w.evaluateJavascript(script,null);return;
                }
                if(isFinishing()||!url.equals(w.getUrl()))return;
                if("/accounts/login/".equals(u.getPath()) || (reset && "/".equals(u.getPath())))Sync.clear(Home.this);
                if(reset||"/accounts/login/".equals(u.getPath())){w.clearHistory();reset=false;}
                CookieManager.getInstance().flush();
                if(!url.equals(w.getUrl()))return;
                retry.setVisibility(View.GONE);
                w.evaluateJavascript(design.toString(),null);
                int page=navigation;
                w.evaluateJavascript("(function(){if(!document.head)return false;var s=document.createElement('style');"
                    +"s.textContent='#care-launch,#install-alerts,#device-alerts{display:none!important}';document.head.appendChild(s);"
                    +"return !!document.querySelector('.pulse-summary')})()",ready->{
                    if(page!=navigation)return;
                    if("/dashboard/".equals(u.getPath()) && "true".equals(ready) && notificationsAllowed()
                            && !Sync.active(Home.this) && !getSharedPreferences("setup",0).getBoolean("paused",false))activate();
                    reminderLink();
                    w.postVisualStateCallback(page,new WebView.VisualStateCallback(){
                        @Override public void onComplete(long id){reveal(page);}
                    });
                });
                String path=u.getPath();
                if(path.startsWith("/medicine/")||path.equals("/dashboard/")||path.startsWith("/health/"))
                    Sync.update(Home.this,null);
                else Sync.refresh(Home.this);
            }
            @Override public void onReceivedHttpError(WebView w,WebResourceRequest req,WebResourceResponse response){
                if(req.isForMainFrame()&&!isFinishing()&&local(req.getUrl())&&"GET".equals(req.getMethod())
                    && "/dashboard/".equals(req.getUrl().getPath())&&response.getStatusCode()>=500
                    && Sync.active(Home.this)&&Sync.state(Home.this).contains("checked")){
                    startActivity(new Intent(Home.this,Offline.class));finish();
                }
            }
            @Override public void onReceivedError(WebView w,WebResourceRequest req,WebResourceError e){
                if(req.isForMainFrame()&&!isFinishing()&&local(req.getUrl())&&Sync.active(Home.this)
                   &&Sync.state(Home.this).contains("checked")){
                    startActivity(new Intent(Home.this,Offline.class));
                    finish();return;
                }
                if(req.isForMainFrame()&&!isFinishing())new AlertDialog.Builder(Home.this)
                    .setTitle("Couldn’t connect").setMessage("Check your connection and try again.")
                    .setPositiveButton("Retry",(d,k)->w.loadUrl(dashboard))
                    .setNegativeButton("Close",null).show();
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView w,ValueCallback<Uri[]> cb,FileChooserParams params){
                if(upload!=null)upload.onReceiveValue(null);
                upload=cb;
                Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*").putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"image/*","application/pdf"});
                boolean onlyImages=params.getAcceptTypes().length>0;
                for(String type:params.getAcceptTypes())if(!type.startsWith("image/"))onlyImages=false;
                if(onlyImages){
                    pick.removeExtra(Intent.EXTRA_MIME_TYPES);
                    pick.setType("image/*");
                }
                try{startActivityForResult(pick,41);}catch(ActivityNotFoundException e){upload=null;return false;}
                return true;
            }
            @Override public void onGeolocationPermissionsShowPrompt(String site,GeolocationPermissions.Callback cb){
                if(!local(Uri.parse(site))){cb.invoke(site,false,false);return;}
                location=cb;origin=site;
                requestPermissions(new String[]{"android.permission.ACCESS_COARSE_LOCATION"},42);
            }
        });
        web.setDownloadListener((url,agent,disposition,mime,size)->{
            Uri u=Uri.parse(url);
            if(!local(u))return;
            new AlertDialog.Builder(this).setTitle("Save to Downloads?")
                .setMessage("Files in Downloads may contain private health information.")
                .setPositiveButton("Save",(d,k)->{
                    DownloadManager.Request r=new DownloadManager.Request(u);
                    String cookie=CookieManager.getInstance().getCookie(url);
                    if(cookie!=null)r.addRequestHeader("Cookie",cookie);
                    r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                    if(Build.VERSION.SDK_INT>=29)r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS,
                        URLUtil.guessFileName(url,disposition,mime));
                    try{getSystemService(DownloadManager.class).enqueue(r);}catch(RuntimeException e){toast("Unable to save file.");}
                }).setNegativeButton("Cancel",null).show();
        });
        if(getIntent().getData()==null && Sync.active(this) && Sync.state(this).contains("checked")
                && !Sync.online(this)){
            startActivity(new Intent(this,Offline.class));finish();return;
        }
        if(!finishLogin(getIntent()))web.loadUrl("alerts".equals(getIntent().getAction())?Sync.SITE+"/notifications/":dashboard);
    }
    @Override public void onActivityResult(int req,int result,Intent data){
        super.onActivityResult(req,result,data);
        if(req==41&&upload!=null){
            Uri file=result==RESULT_OK&&data!=null?data.getData():null;
            upload.onReceiveValue(file!=null&&"content".equals(file.getScheme())?new Uri[]{file}:null);upload=null;
        }
    }
    @Override public void onRequestPermissionsResult(int r,String[] p,int[] results){
        super.onRequestPermissionsResult(r,p,results);
        if(r==43){enabling=false;if(notificationsAllowed())activate();else reminderLink();}
        if(r==42&&location!=null){location.invoke(origin,results.length>0&&results[0]==0,false);location=null;}
    }
    @Override public void onBackPressed(){if(web.canGoBack())web.goBack();else super.onBackPressed();}
    @Override public void onPause(){DisplayPrefs.sync(this);updates.pause();super.onPause();CookieManager.getInstance().flush();if(Outbox.pending(this))Outbox.retry(this);}
    @Override public void onResume(){super.onResume();updates.resume();
        if(enabling && notificationsAllowed())activate();
        else if(launch==null)Sync.refresh(this);
        if(launch==null)reminderLink();}
    @Override public void onWindowFocusChanged(boolean focused){
        super.onWindowFocusChanged(focused);
        if(focused&&web!=null&&launch==null)reminderLink();
    }
    @Override public void onDestroy(){updates.close();web.destroy();super.onDestroy();}
}
