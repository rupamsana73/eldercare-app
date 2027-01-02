package app.mediguardian.reminders;

public class VoiceRouteTest {
    public static void main(String[] args){
        for(String lang:new String[]{"bn","hi","en"}){
            if(!VoiceRoute.eligible(lang,lang,false,false)
                ||VoiceRoute.eligible(lang,lang,true,false)
                ||VoiceRoute.eligible(lang,lang,false,true)
                ||VoiceRoute.eligible(lang,"fr",false,false))throw new AssertionError(lang);
        }
        if(!VoiceRoute.retry(false,"com.samsung.SMT",true)
            ||!VoiceRoute.retry(false,null,true)
            ||VoiceRoute.retry(false,VoiceRoute.GOOGLE,true)
            ||VoiceRoute.retry(true,"com.samsung.SMT",true)
            ||VoiceRoute.retry(false,"com.samsung.SMT",false))throw new AssertionError();
        System.out.println("Default / Google route and offline-language checks passed");
    }
}
