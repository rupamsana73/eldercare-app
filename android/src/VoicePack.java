package app.mediguardian.reminders;

/** No speech engine or network is needed for these three fixed phrases. */
final class VoicePack {
    static String language(String saved,String ui){
        if(saved!=null)return saved;
        return "bn".equals(ui)||"hi".equals(ui)?ui:"en";
    }
    static String clip(String lang){
        if(!"bn".equals(lang)&&!"en".equals(lang)&&!"hi".equals(lang))
            throw new IllegalArgumentException("Unsupported reminder language");
        return "prompt_"+lang;
    }
    static boolean names(String saved,boolean setting){
        return saved!=null&&!saved.isEmpty()&&setting;
    }
}
