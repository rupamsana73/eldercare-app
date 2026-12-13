"""Notification centre and JSON polling endpoint."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from accounts.models import Notification
from accounts.services import notifications as notification_service


@login_required
@require_GET
def notification_list(request):
    items = Notification.objects.filter(user=request.user)[:100]
    return render(
        request,
        "notifications/list.html",
        {
            "notifications": items,
            "unread": notification_service.unread_count(request.user),
            "page_title": "Notifications",
        },
    )


@login_required
@require_POST
def mark_read(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
    notification.mark_read()
    return redirect(notification.url or "notification_list")


@login_required
@require_POST
def mark_all_read(request):
    notification_service.mark_all_read(request.user)
    return redirect("notification_list")


@login_required
@require_GET
def notification_feed(request):
    """JSON feed for the header badge (polled every 60s by static/app.js)."""
    items = Notification.objects.filter(user=request.user, is_read=False)[:10]
    return JsonResponse(
        {
            "unread": notification_service.unread_count(request.user),
            "items": [
                {
                    "id": item.pk,
                    "title": item.title,
                    "message": item.message,
                    "url": item.url,
                    "created": item.created_at.strftime("%d %b, %H:%M"),
                }
                for item in items
            ],
        }
    )
