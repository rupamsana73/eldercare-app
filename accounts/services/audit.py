"""Append-only audit logging for security-relevant actions."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def client_ip(request):
    """Best-effort client IP, honouring the proxy header used on Render."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log(request, action, *, user=None, target="", target_user=None, detail=""):
    """Write an :class:`accounts.models.AuditLog` row.

    Audit logging must never break a request: any failure is swallowed and
    reported through the ``accounts`` logger.
    """
    from accounts.models import AuditLog

    actor = user
    if actor is None and request is not None and request.user.is_authenticated:
        actor = request.user

    try:
        return AuditLog.objects.create(
            user=actor if getattr(actor, "pk", None) else None,
            action=action,
            target=str(target)[:200],
            target_user=target_user if getattr(target_user, "pk", None) else None,
            detail=str(detail)[:2000],
            ip_address=client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:300] if request else ""),
        )
    except Exception:  # pragma: no cover - defensive
        logger.exception("Could not write audit log entry for action %s", action)
        return None
