package app.mediguardian.reminders;

import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.*;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.widget.ProgressBar;
import java.io.*;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import javax.net.ssl.HttpsURLConnection;
import java.net.URL;
import org.json.JSONObject;

/** Check only while in use. Downloads start exclusively from the Update button. */
final class Updates {
    static final String ROOT=Sync.SITE+"/android/releases/";
    static final ExecutorService worker=Executors.newSingleThreadExecutor();
    static final int LIMIT=32*1024*1024;
    final Home home;
    final Handler ui=new Handler(Looper.getMainLooper());
    final Runnable poll=()->check(false);
    boolean foreground,busy,waiting;
    long lastCheck;
    AlertDialog dialog;
    File ready;
    Updates(Home h){home=h;}
    void resume(){
        foreground=true;
        if(waiting){
            waiting=false;
            if(home.getPackageManager().canRequestPackageInstalls())install();
            else home.toast("Installation cancelled. Check for updates to try again.");
        }else if(ready!=null && !busy)install();
        else if(home.launch==null)check(false);
    }
    void pause(){foreground=false;ui.removeCallbacks(poll);}
    void close(){pause();if(dialog!=null)dialog.dismiss();}
    boolean visible(){return foreground&&!home.isFinishing()&&!home.isDestroyed()&&home.launch==null;}
    static HttpsURLConnection open(String path)throws IOException{
        HttpsURLConnection c=(HttpsURLConnection)new URL(ROOT+path).openConnection();
        c.setUseCaches(false);c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(10000);c.setReadTimeout(25000);
        c.setRequestProperty("Accept-Encoding","identity");
        return c;
    }
    static JSONObject latest()throws Exception{
        HttpsURLConnection c=open("latest.json");
        try{
            if(c.getResponseCode()!=200)throw new IOException();
            try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){
                byte[] buffer=new byte[1024];
                for(int n;(n=in.read(buffer))!=-1;){
                    if(out.size()+n>8192)throw new IOException();
                    out.write(buffer,0,n);
                }
                return new JSONObject(out.toString("UTF-8"));
            }
        }finally{c.disconnect();}
    }
    void check(boolean manual){
        if(!visible())return;
        ui.removeCallbacks(poll);
        ui.postDelayed(poll,4*3600000L);
        if(busy || (dialog!=null && dialog.isShowing()))return;
        long now=SystemClock.elapsedRealtime();
        if(!manual && lastCheck!=0 && now-lastCheck<1800000L)return;
        lastCheck=now;busy=true;
        if(manual)home.toast("Checking for updates…");
        worker.execute(()->{
            try{
                int installed=home.getPackageManager().getPackageInfo(home.getPackageName(),0).versionCode;
                JSONObject info=latest();
                int version=info.getInt("versionCode"), size=info.getInt("bytes");
                String hash=info.getString("sha256");
                if(size<=0||size>LIMIT||version<=0||!hash.matches("[a-f0-9]{64}"))throw new IOException();
                ui.post(()->{
                    busy=false;
                    if(!visible()){lastCheck=0;return;}
                    if(version<=installed){if(manual)home.toast("Mediguardian is up to date.");return;}
                    if(!manual&&home.getSharedPreferences("updates",0).getLong("later"+version,0)>System.currentTimeMillis())return;
                    dialog=new AlertDialog.Builder(home).setTitle("Mediguardian V"+version+" is available")
                        .setMessage("Download the latest update ("+((size+1023)/1024)+" KB)? Android will ask before installing.")
                        .setPositiveButton("Update",(d,w)->download(version,size,hash))
                        .setNegativeButton("Later",(d,w)->home.getSharedPreferences("updates",0).edit()
                            .putLong("later"+version,System.currentTimeMillis()+86400000L).apply()).show();
                });
            }catch(Exception failure){
                ui.post(()->{busy=false;lastCheck=0;if(manual&&visible())home.toast("Couldn’t check. Try again when online.");});
            }
        });
    }
    void download(int version,int size,String hash){
        busy=true;
        ProgressBar bar=new ProgressBar(home,null,android.R.attr.progressBarStyleHorizontal);
        bar.setMax(size);bar.setPadding(48,40,48,48);
        dialog=new AlertDialog.Builder(home).setTitle("Downloading V"+version).setView(bar)
            .setNegativeButton("Hide",null).show();
        worker.execute(()->{
            File file=new File(home.getCacheDir(),"guardian-"+version+".apk");
            try{
                File tmp=File.createTempFile("update",".part",home.getCacheDir());
                try{
                    HttpsURLConnection c=open("Mediguardian.apk?v="+version);
                    MessageDigest digest=MessageDigest.getInstance("SHA-256");
                    try{
                        if(c.getResponseCode()!=200)throw new IOException();
                        try(InputStream in=c.getInputStream();FileOutputStream out=new FileOutputStream(tmp)){
                            byte[] buffer=new byte[32768];int total=0;
                            for(int n;(n=in.read(buffer))!=-1;){
                                total+=n;if(total>size)throw new IOException();
                                digest.update(buffer,0,n);out.write(buffer,0,n);
                                int value=total;ui.post(()->bar.setProgress(value));
                            }
                            if(total!=size||!home.hex(digest.digest()).equals(hash))throw new IOException();
                        }
                    }finally{c.disconnect();}
                    if(!tmp.renameTo(file))throw new IOException();
                }finally{tmp.delete();}
                PackageManager pm=home.getPackageManager();
                PackageInfo self=pm.getPackageInfo(home.getPackageName(),PackageManager.GET_SIGNATURES);
                PackageInfo apk=pm.getPackageArchiveInfo(file.getAbsolutePath(),PackageManager.GET_SIGNATURES);
                if(apk==null||!self.packageName.equals(apk.packageName)||apk.versionCode!=version||
                   version<=self.versionCode||self.signatures==null||self.signatures.length==0||
                   !Arrays.equals(self.signatures,apk.signatures))throw new IOException();
                ui.post(()->{busy=false;dialog.dismiss();ready=file;if(visible())install();});
            }catch(Exception failure){
                file.delete();
                ui.post(()->{
                    busy=false;dialog.dismiss();
                    if(visible())dialog=new AlertDialog.Builder(home).setTitle("Update unavailable")
                        .setMessage("The download could not be verified. Your existing app is unchanged.")
                        .setPositiveButton("Retry",(d,w)->check(true)).setNegativeButton("Close",null).show();
                });
            }
        });
    }
    void install(){
        if(ready==null||!ready.isFile())return;
        if(!home.getPackageManager().canRequestPackageInstalls()){
            dialog=new AlertDialog.Builder(home).setTitle("Allow this update")
                .setMessage("Android needs permission to install updates from Mediguardian. Allow this source, then come back to confirm installation.")
                .setPositiveButton("Open settings",(d,w)->{
                    waiting=true;
                    home.external(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+home.getPackageName())));
                }).setNegativeButton("Cancel",(d,w)->ready=null).setOnCancelListener(d->ready=null).show();
            return;
        }
        Uri uri=Uri.parse("content://"+home.getPackageName()+".updates/"+ready.getName());
        ready=null;
        home.external(new Intent(Intent.ACTION_VIEW).setDataAndType(uri,UpdateFile.MIME)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
    }
}
