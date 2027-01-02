package app.mediguardian.reminders;

import static app.mediguardian.reminders.SoundPolicy.*;
import static app.mediguardian.reminders.SoundPolicy.State.*;

public class SoundPolicyTest {
    static int checks;
    static void check(boolean ok){
        if(!ok)throw new AssertionError("Check "+checks);
        checks++;
    }
    public static void main(String[] args){
        for(int api=26;api<=35;api++){
            check(useSystemTone(api,true)==(api<=33));
            check(!useSystemTone(api,false));
            check(backup(api,READY,true,true,false)==(api<=33));
            check(!backup(api,READY,true,true,true));
            check(!backup(api,READY,false,true,false));
            check(!backup(api,READY,true,false,false));
            for(State s:State.values())if(s!=READY)check(!backup(api,s,true,true,false));
        }
        check(inspect(false,4,true,5,false)==DISABLED);
        check(inspect(true,0,true,5,false)==DISABLED);
        check(inspect(true,2,true,5,false)==SILENT);
        check(inspect(true,4,false,5,false)==SILENT);
        check(inspect(true,3,true,0,false)==MUTED);
        check(inspect(true,4,true,3,true)==DND);
        check(inspect(true,4,true,5,false)==READY);
        long length=0;
        for(long ms:vibration())length+=ms;
        check(length==5000);
        System.out.println(checks+" sound policy checks passed (API 26-35 inputs)");
    }
}
