package app.mediguardian.reminders;

import java.time.*;

final class PlanWindow {
    static LocalDate day(long ms, ZoneId zone){
        return Instant.ofEpochMilli(ms).atZone(zone).toLocalDate();
    }
    static int remaining(LocalDate today,LocalDate last){
        return Math.min(14,Math.max(0,(int)(last.toEpochDay()-today.toEpochDay()+1)));
    }
    static boolean include(long stamp,long now,LocalDate selected,ZoneId zone){
        return day(stamp,zone).equals(selected) ||
            (selected.equals(day(now,zone)) && LocalDose.due(stamp,now));
    }
    static boolean refresh(long checked,long now,boolean pending){
        return pending||checked<=0||now<checked||now-checked>=45000;
    }
}
