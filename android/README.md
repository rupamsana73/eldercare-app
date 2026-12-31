# Mediguardian for Android, build 6

This development build runs the existing Mediguardian interface inside an origin-restricted WebView and uses Android alarms, notifications and background jobs. A network connection is needed for the dashboard and sign-in. The browser and app have separate sessions. Browser sign-in uses a short-lived, single-use ticket bound to a verifier on the originating phone. Never share the return link.

## Build
Use JDK 17, Android SDK platform 35 and build-tools 35.0.0 on Windows. Set JAVA_HOME and ANDROID_HOME. Run build.ps1 from the extracted directory. It creates a new development key if none is available. A new key cannot update an existing installation. The supplied APK uses the original preview key. Keep that key private and use production signing before distribution.

## Setup and checks
1. Update the preview or an earlier build. Sign in with your password or choose a Google account. If the browser blocks automatic return, tap Return to Mediguardian. Confirm the account on the dashboard.
2. Open the dashboard bell or Alerts. Tap Turn on notifications. If prompted, allow notifications. Already permitted devices sync automatically. Use the same button for precise timing or Android sound settings.
3. Confirm two simultaneous demo reminders arrive with the app closed. Snooze one for ten minutes and confirm only the other is updated by Taken. Taken requires connectivity and an unlocked device. Never act on a test notification. Separate legacy alarms can be stopped from their notifications.
4. Check denied permissions, sign-out and reboot. Sync stores up to 14 days of personal reminder times, medicine labels and dose keys in app-private storage and refreshes on navigation and periodically when online. Offline changes may be delayed. Check the current dashboard before taking a dose.

The Android launcher uses adaptive foreground and background layers, a themed icon and a separate notification silhouette. The phone layout is bundled in res/raw/guardian_ui.js.

## In-app updates from V7
V7 checks when opened and periodically while foregrounded. Later defers a specific version by one day. The bell menu can check manually. The download is limited to the fixed HTTPS origin. Android verifies installation and asks the user for approval.

For each new version increment versionCode and versionName in AndroidManifest.xml. Build with the original private signing key, then run prepare-release.ps1 -Apk <path> and publish both release files in the same commit. Only this release folder is served. Do not commit a signing key. This update channel is for the existing preview installations and uses their development certificate.

V8 adds smoother navigation, touch feedback and a version badge beside Check for updates. Test with reduced motion on and off.

V9 uses lavender, lilac, cloud white and slate blue across the launcher, Android screens and website.
