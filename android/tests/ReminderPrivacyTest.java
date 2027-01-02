package app.mediguardian.reminders;

public class ReminderPrivacyTest {
    public static void main(String[] args){
        for(boolean hidden:new boolean[]{true,false}){
            ReminderPrivacy p=new ReminderPrivacy(hidden);
            if(!p.title("Example","Reminder").equals(hidden?"Reminder":"Example")
                || !p.text("1 tablet","08:45").equals(hidden?"08:45":"1 tablet  ·  08:45")
                || !p.text("","08:45").equals("08:45") || p.actions()==hidden
                || !p.allowPlayback(""))throw new AssertionError();
            for(String language:new String[]{"en","bn","hi"})
                if(p.allowPlayback(language)==hidden)throw new AssertionError(language);
        }
        System.out.println("Private and standard reminder checks passed");
    }
}
