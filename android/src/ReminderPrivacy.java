package app.mediguardian.reminders;

/** Apply the same disclosure rules to notifications, actions, widget and speech. */
final class ReminderPrivacy {
    final boolean hidden;
    ReminderPrivacy(boolean hidden){this.hidden=hidden;}
    String title(String name,String generic){return hidden?generic:name;}
    String text(String dose,String time){return hidden||dose.isEmpty()?time:dose+"  ·  "+time;}
    boolean actions(){return !hidden;}
    boolean allowPlayback(String language){return !hidden||language.isEmpty();}
}
