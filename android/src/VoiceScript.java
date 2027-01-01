package app.mediguardian.reminders;

final class VoiceScript {
    static int repeats(boolean longer) { return longer ? 5 : 3; }
    static final int GAP_MS = 1050;
    static String line(String lang, String name) {
        String clean = name.replaceAll("[\\p{Cntrl}\\s]+", " ").trim();
        if ("bn".equals(lang))
            return "আপনার ওষুধ খাওয়ার সময় হয়েছে। ওষুধের নাম, " + clean + "।";
        if ("hi".equals(lang))
            return "आपकी दवा लेने का समय हो गया है। दवा का नाम है, " + clean + "।";
        return "It is time for your medicine. Medicine name, " + clean + ".";
    }
}
