$ErrorActionPreference="Stop"
$PSNativeCommandUseErrorActionPreference=$true
$jdk="$env:JAVA_HOME/bin"
$bt="$env:ANDROID_HOME/build-tools/35.0.0"
$jar="$env:ANDROID_HOME/platforms/android-35/android.jar"
$out=(New-Item -ItemType Directory -Force buildAndroid).FullName
$apk="$pwd/Mediguardian-Android-v8.apk"
& "$bt/aapt2.exe" compile --dir res -o "$out/res.zip"
& "$bt/aapt2.exe" link -I $jar --manifest AndroidManifest.xml -o "$out/base.apk" "$out/res.zip"
$classes=(New-Item -ItemType Directory -Force "$out/classes-$([guid]::NewGuid())").FullName
& "$jdk/javac.exe" -encoding UTF-8 --release 8 -classpath $jar -d $classes (Get-ChildItem src/*.java).FullName
& "$jdk/java.exe" -cp "$bt/lib/d8.jar" com.android.tools.r8.D8 --lib $jar --min-api 26 --output $out (Get-ChildItem "$classes/app/mediguardian/reminders/*.class").FullName
& "$jdk/jar.exe" uf "$out/base.apk" -C $out classes.dex
& "$bt/zipalign.exe" -f 4 "$out/base.apk" "$out/aligned.apk"
if (!(Test-Path "$out/debug.jks")) {
 & "$jdk/keytool.exe" -genkeypair -keystore "$out/debug.jks" -storepass android -keypass android -alias androiddebugkey -dname "CN=Mediguardian Preview" -keyalg RSA -validity 3650
}
& "$jdk/java.exe" -jar "$bt/lib/apksigner.jar" sign --ks "$out/debug.jks" --ks-pass pass:android --out $apk "$out/aligned.apk"
& "$jdk/java.exe" -jar "$bt/lib/apksigner.jar" verify --verbose $apk
& "$bt/aapt.exe" dump badging $apk | Select-String 'package: name|launchable-activity'



