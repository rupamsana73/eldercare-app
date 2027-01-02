package app.mediguardian.reminders;

final class SoundPolicy {
    enum State { DISABLED, SILENT, MUTED, DND, READY }
    static boolean useSystemTone(int api,boolean systemToneAvailable){
        return api<=33 && systemToneAvailable;
    }
    static boolean backup(int api,State state,boolean original,boolean normal,boolean playing){
        return api<=33 && state==State.READY && original && normal && !playing;
    }
    static State inspect(boolean enabled,int importance,boolean tone,int volume,boolean filtered){
        if(!enabled||importance==0)return State.DISABLED;
        if(importance<3||!tone)return State.SILENT;
        if(volume==0)return State.MUTED;
        if(filtered)return State.DND;
        return State.READY;
    }
    static long[] vibration(){return new long[]{0,900,125,900,125,900,125,900,125,900};}
}
