"""Generate daily dose records and close out overdue doses.

The original command is preserved as a thin wrapper around the shared dose
service so cron jobs keep working unchanged.

Usage::

    python manage.py generate_daily_doses
    python manage.py generate_daily_doses --days-ahead 2 --mark-missed
    python manage.py generate_daily_doses --cleanup --cleanup-days 180
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts import constants
from accounts.models import MedicineDoseLog
from accounts.services import doses


class Command(BaseCommand):
    help = "Generate dose records for today/tomorrow and optionally close overdue doses."

    def add_arguments(self, parser):
        parser.add_argument(
            "--days-ahead",
            type=int,
            default=1,
            help="How many days ahead to generate (default: 1 = tomorrow).",
        )
        parser.add_argument(
            "--mark-missed",
            action="store_true",
            help="Mark pending doses past their grace window as missed.",
        )
        parser.add_argument(
            "--cleanup",
            action="store_true",
            help="Delete dose history older than --cleanup-days (off by default).",
        )
        parser.add_argument(
            "--cleanup-days",
            type=int,
            default=365,
            help="Age in days for --cleanup (default: 365).",
        )

    def handle(self, *args, **options):
        created = doses.generate_all(days_ahead=max(0, options["days_ahead"]))
        self.stdout.write(
            self.style.SUCCESS(f"Generated {created} new dose record(s).")
        )

        if options["mark_missed"]:
            updated = doses.mark_overdue_doses()
            self.stdout.write(f"Marked {updated} overdue dose(s) as missed.")

        if options["cleanup"]:
            cutoff = timezone.localdate() - timedelta(days=options["cleanup_days"])
            old = MedicineDoseLog.objects.filter(
                date__lt=cutoff,
                status__in=[
                    constants.DoseStatus.TAKEN.value,
                    constants.DoseStatus.MISSED.value,
                    constants.DoseStatus.SKIPPED.value,
                ],
            )
            count = old.count()
            old.delete()
            self.stdout.write(
                self.style.WARNING(f"Deleted {count} dose record(s) older than {cutoff}.")
            )
