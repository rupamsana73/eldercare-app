package app.mediguardian.reminders;

public class VoicePackTest {
    public static void main(String[] args){
        for(String lang:new String[]{"bn","en","hi"}){
            if(!VoicePack.language(null,lang).equals(lang)
                ||!VoicePack.clip(lang).equals("prompt_"+lang)
                ||!VoicePack.language("",lang).isEmpty()
                ||!VoicePack.language(lang,"en").equals(lang)
                ||VoicePack.names(lang,false)||!VoicePack.names(lang,true))throw new AssertionError(lang);
        }
        if(VoicePack.names(null,true)||VoicePack.names("",true)
            ||!"en".equals(VoicePack.language(null,"fr")))throw new AssertionError();
        System.out.println("Bundled prompts and V20 preference migration passed");
    }
}
