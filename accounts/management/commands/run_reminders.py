"""Run the reminder engine once (cron friendly).

Example crontab on a host without Celery::

    */5 * * * * cd /app && .venv/bin/python manage.py run_reminders >> logs/reminders.log 2>&1
"""

from django.core.management.base import BaseCommand

from accounts.services import reminders


class Command(BaseCommand):
    help = "Generate doses, send due reminders, close missed doses and daily summaries."

    def add_arguments(self, parser):
        parser.add_argument(
            "--only",
            choices=["due", "missed", "summary", "generate"],
            help="Run a single job instead of all of them.",
        )

    def handle(self, *args, **options):
        only = options.get("only")
        if only == "due":
            result = {"reminders_sent": reminders.send_due_reminders()}
        elif only == "missed":
            result = {"doses_missed": reminders.mark_missed()}
        elif only == "summary":
            result = {"summaries_sent": reminders.send_daily_summaries()}
        elif only == "generate":
            from accounts.services import doses

            result = {"doses_generated": doses.generate_all(days_ahead=1)}
        else:
            result = reminders.run_all()

        for key, value in result.items():
            self.stdout.write(f"{key}: {value}")
        self.stdout.write(self.style.SUCCESS("Reminder run complete."))
