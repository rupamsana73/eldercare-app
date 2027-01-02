package app.mediguardian.reminders;
public class LocalDoseTest {
    static void check(boolean b){if(!b)throw new AssertionError();}
    public static void main(String[] args){
        long now=1900000000000L;
        check(LocalDose.visible(now+1,now,false,false));
        check(!LocalDose.due(now+1,now));
        check(LocalDose.due(now,now));
        check(LocalDose.due(now-14399999,now));
        check(!LocalDose.visible(now-14400000,now,false,false));
        check(!LocalDose.visible(now,now,true,false));
        check(!LocalDose.visible(now,now,false,true));
        check(!LocalDose.conflict(0)&&!LocalDose.conflict(503)&&LocalDose.conflict(409));
        System.out.println("Offline eligibility, widget filtering, retry checks passed");
    }
}
