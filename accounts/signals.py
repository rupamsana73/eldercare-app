"""Model signals: profile creation, dose generation and audit hooks."""

from __future__ import annotations

import logging

from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from . import constants
from .models import Medicine, UserProfile

logger = logging.getLogger(__name__)


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Every user gets a profile; staff are administrators by default."""
    if not created:
        return
    role = constants.Role.ADMIN if instance.is_staff or instance.is_superuser else constants.Role.ELDERLY
    UserProfile.objects.get_or_create(user=instance, defaults={"role": role})


@receiver(post_save, sender=Medicine)
def generate_dose_logs(sender, instance, created, **kwargs):
    """Create today's dose rows as soon as a medicine exists.

    Later days are handled by ``accounts.tasks`` / the ``run_reminders``
    command, which is idempotent and never duplicates rows.
    """
    if not created:
        return
    if instance.status != constants.MedicineStatus.ACTIVE:
        return
    try:
        from django.utils import timezone

        from .services import doses

        doses.generate_doses_for_date(instance, timezone.localdate())
    except Exception:  # pragma: no cover - never break medicine creation
        logger.exception("Could not generate dose logs for medicine %s", instance.pk)
