"""A private monthly snapshot based on saved dose logs and readings."""
from collections import Counter, defaultdict
from datetime import timedelta
from io import BytesIO

from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from accounts.models import DOSE_GRACE_HOURS


def build(user, month):
    end = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    now = timezone.localtime()
    daily = defaultdict(Counter)
    total = Counter()
    for dose in user.dose_logs.filter(date__gte=month, date__lt=end, date__lte=now.date()):
        if dose.status == 'Pending' and dose.scheduled_datetime > now:
            continue
        status = dose.status
        if status == 'Pending' and dose.scheduled_datetime < now - timedelta(hours=DOSE_GRACE_HOURS):
            status = 'Unconfirmed'
        daily[dose.date][status] += 1
        total[status] += 1
    readings = user.health_records.filter(measured_at__date__gte=month,
        measured_at__date__lt=end, measured_at__lte=now).order_by('measured_at')
    buf = BytesIO()
    doc = Canvas(buf, pagesize=A4)
    doc.setTitle(f"Mediguardian | {month:%B %Y}")
    navy, purple, tint = '#35446A', '#7765B5', '#EDE9FA'

    def label(x, y, text, size=10, bold=False, color=navy):
        doc.setFillColor(color)
        doc.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
        doc.drawString(x, y, str(text))

    def page():
        doc.setFillColor(navy)
        doc.roundRect(34, 718, 527, 92, 14, fill=1, stroke=0)
        label(53, 778, "MEDIGUARDIAN     /     MONTHLY HEALTH REPORT", 11, True, tint)
        label(53, 740, f"{month:%B %Y}", 24, True, "#FFFFFF")
        label(354, 743, f"Created {now:%d %b %Y  %H:%M %Z}", 10, False, tint)
        label(37, 35, "Private  /  Saved records only. No diagnosis or treatment advice.", 9)
        label(498, 35, f"Page {doc.getPageNumber()}", 9, True)
        return 685

    def table(y, title, columns, headers, rows):
        def heading(top):
            label(38, top, title, 15, True)
            doc.setFillColor(tint)
            doc.roundRect(35, top-38, 525, 24, 5, fill=1, stroke=0)
            for x, value in zip(columns, headers):
                label(x, top-30, value, 9, True)
            return top-55

        if y < 145:
            doc.showPage()
            y = page()
        y = heading(y)
        empty = True
        for row in rows:
            empty = False
            if y < 64:
                doc.showPage()
                y = heading(page())
            for x, value in zip(columns, row):
                label(x, y, value)
            y -= 18
        if empty:
            label(44, y, "No records for this period.")
            y -= 18
        return y-20

    y = page()
    statuses = ['Taken', 'Pending', 'Missed', 'Skipped', 'Unconfirmed']
    label(38, y, f"{sum(total.values())} doses logged   /   {total['Taken']} taken   /   {readings.count()} health readings", 13, True, purple)
    label(38, y-21, "Unconfirmed means no update was recorded within the reminder window.", 10)
    y = table(y-58, 'Daily medication log', [44,134,213,295,374,454], ['Date']+statuses,
              ([f"{day:%d %b}"] + [daily[day][s] for s in statuses] for day in sorted(daily)))
    table(y, 'Health readings', [44,188,379,476], ["Date and time", "Measurement", "Value", "Unit"],
          ([f"{timezone.localtime(r.measured_at):%d %b  %H:%M}", r.get_metric_display(), r.display_value, r.unit]
           for r in readings.iterator()))
    doc.save()
    return buf.getvalue()
