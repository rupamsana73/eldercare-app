package app.mediguardian.reminders;

import android.content.Context;
import android.graphics.*;
import android.os.SystemClock;
import android.view.View;
import android.animation.ValueAnimator;

final class Launch extends View {
    final long started=SystemClock.uptimeMillis();
    final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    final android.graphics.drawable.Drawable logo;
    final Path mask=new Path();
    final float density;
    final boolean dark;
    final boolean motion=ValueAnimator.areAnimatorsEnabled();
    Launch(Context c){
        super(c);
        dark=DisplayPrefs.dark(c);
        density=getResources().getDisplayMetrics().density;
        setClickable(true);
        setContentDescription("Opening Mediguardian");
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        logo=c.getDrawable(c.getResources().getIdentifier("logo","drawable",c.getPackageName()));
        logo.setBounds(-45,-45,45,45);
        mask.addRoundRect(-45,-45,45,45,25,25,Path.Direction.CW);
    }
    @Override protected void onDraw(Canvas c){
        float t=(SystemClock.uptimeMillis()-started)/1400f;
        float phase=motion?t%1:0;
        float pulse=(float)Math.pow(Math.sin(Math.PI*phase),6);
        c.drawColor(dark?0xff111424:0xffF8F9FD);
        c.translate(getWidth()/2f,getHeight()/2f-24*density);
        c.scale(density,density);
        paint.setColor(0xffEDE9FA);c.drawCircle(0,0,62+pulse*5,paint);
        c.save();c.scale(1+.055f*pulse,1+.055f*pulse);
        c.clipPath(mask);
        logo.draw(c);
        c.restore();
        paint.setStyle(Paint.Style.FILL);paint.setColor(dark?0xffeff1ff:0xff35446A);
        paint.setTextSize(27);c.drawText("Mediguardian",0,106,paint);
        for(int n=0;n<3;n++){
            paint.setColor(0xff7765B5);
            paint.setAlpha(motion?(int)(145+105*Math.cos(6.283*(phase-n*.17))):180);
            c.drawCircle((n-1)*14,137,3,paint);
        }
        if(motion)postInvalidateOnAnimation();
    }
}
