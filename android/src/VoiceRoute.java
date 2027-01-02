package app.mediguardian.reminders;

final class VoiceRoute {
    static final String GOOGLE="com.google.android.tts";
    static boolean retry(boolean triedGoogle,String preferred,boolean installed){
        return installed && !triedGoogle && !GOOGLE.equals(preferred);
    }
    static boolean eligible(String language,String candidate,boolean network,boolean missing){
        return !language.isEmpty() && language.equals(candidate) && !network && !missing;
    }
}
