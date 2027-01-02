package app.mediguardian.reminders;

final class LocalDose {
    static final long WINDOW=14400000L;
    static boolean due(long at,long now){
        return at>0 && at<=now && now-at<WINDOW;
    }
    static boolean visible(long at,long now,boolean appointment,boolean recorded){
        return !appointment&&!recorded&&(at>now||due(at,now));
    }
    static boolean conflict(int status){return status==409||status==400||status==403;}
}
