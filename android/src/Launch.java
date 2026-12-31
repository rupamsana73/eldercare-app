package app.mediguardian.reminders;

import android.content.Context;
import android.graphics.*;
import android.os.SystemClock;
import android.view.View;
import android.animation.ValueAnimator;

final class Launch extends View {
    final long started=SystemClock.uptimeMillis();
    final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    final Path beat=new Path();
    final float density;
    final boolean motion=ValueAnimator.areAnimatorsEnabled();
    Launch(Context c){
        super(c);
        density=getResources().getDisplayMetrics().density;
        setClickable(true);
        setContentDescription("Opening Mediguardian");
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        beat.moveTo(-29,0);beat.lineTo(-15,0);beat.lineTo(-6,-21);
        beat.lineTo(6,21);beat.lineTo(15,0);beat.lineTo(29,0);
    }
    @Override protected void onDraw(Canvas c){
        float t=(SystemClock.uptimeMillis()-started)/1400f;
        float phase=motion?t%1:0;
        float pulse=(float)Math.pow(Math.sin(Math.PI*phase),6);
        c.drawColor(0xfff7f8ff);
        c.translate(getWidth()/2f,getHeight()/2f-24*density);
        c.scale(density,density);
        paint.setColor(0xffecebff);c.drawCircle(0,0,62+pulse*5,paint);
        c.save();c.scale(1+.055f*pulse,1+.055f*pulse);
        paint.setColor(0xff4e45db);c.drawRoundRect(-43,-43,43,43,23,23,paint);
        paint.setColor(Color.WHITE);paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(6);c.drawPath(beat,paint);c.restore();
        paint.setStyle(Paint.Style.FILL);paint.setColor(0xff191e40);
        paint.setTextSize(27);c.drawText("Mediguardian",0,106,paint);
        for(int n=0;n<3;n++){
            paint.setColor(0xff5146d8);
            paint.setAlpha(motion?(int)(145+105*Math.cos(6.283*(phase-n*.17))):180);
            c.drawCircle((n-1)*14,137,3,paint);
        }
        if(motion)postInvalidateOnAnimation();
    }
}
