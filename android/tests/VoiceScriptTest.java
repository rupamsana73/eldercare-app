package app.mediguardian.reminders;

// Run with javac and java, without an Android device.
public class VoiceScriptTest {
    public static void main(String[] args) {
        if (VoiceScript.repeats(false)!=3 || VoiceScript.repeats(true)!=5) throw new AssertionError();
        for(String name:new String[]{"Sample A","নমুনা","नमूना"}) {
            String bn=VoiceScript.line("bn", name);
            String hi=VoiceScript.line("hi", name);
            if (!bn.equals("আপনার ওষুধ খাওয়ার সময় হয়েছে। ওষুধের নাম, "+name+"।")) throw new AssertionError();
            if (!hi.equals("आपकी दवा लेने का समय हो गया है। दवा का नाम है, "+name+"।")) throw new AssertionError();
        }
        if(!VoiceScript.line("en","  Example\n One  ").endsWith("Example One."))throw new AssertionError();
        System.out.println("Voice script checks passed");
    }
}
