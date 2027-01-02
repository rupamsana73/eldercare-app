package app.mediguardian.reminders;

import java.time.*;

public class PlanWindowTest {
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] args){
        for(String z:new String[]{"Asia/Kolkata","America/New_York","Europe/London"}){
            ZoneId zone=ZoneId.of(z);
            LocalDate today=LocalDate.of(2026,3,8);
            long now=today.atTime(0,30).atZone(zone).toInstant().toEpochMilli();
            long yesterday=now-3600000;
            long tomorrow=today.plusDays(1).atStartOfDay(zone).toInstant().toEpochMilli();
            check(PlanWindow.include(yesterday,now,today,zone));
            check(!PlanWindow.include(yesterday,now,today.plusDays(1),zone));
            check(!PlanWindow.include(tomorrow,now,today,zone));
            check(PlanWindow.include(tomorrow,now,today.plusDays(1),zone));
            check(PlanWindow.remaining(today,today.plusDays(13))==14);
            check(PlanWindow.remaining(today,today)==1);
            check(PlanWindow.remaining(today,today.minusDays(1))==0);
            check(!PlanWindow.refresh(now-1000,now,false));
            check(PlanWindow.refresh(now-1000,now,true));
            check(PlanWindow.refresh(now-45000,now,false));
        }
        System.out.println("Date boundaries, expiry and sync checks passed");
    }
}
