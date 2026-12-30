"""The Medigurdian assistant: transcript storage + safe answers."""

from __future__ import annotations

import json
import logging

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.forms import AssistantQuestionForm
from accounts.models import AssistantConversation, AssistantMessage
from accounts.services import ai

logger = logging.getLogger(__name__)

# Keeps the transcript bounded so a long session cannot grow without limit.
MAX_TURNS = 40


def _latest_conversation(user, title):
    conversation = AssistantConversation.objects.filter(user=user).order_by("-updated_at", "-pk").first()
    if conversation is None:
        conversation = AssistantConversation.objects.create(user=user, title=title)
    return conversation


@login_required
@require_GET
def assistant(request):
    conversation = _latest_conversation(request.user, "My questions")
    return render(
        request,
        "assistant/assistant.html",
        {
            "conversation": conversation,
            "conversation_messages": conversation.messages.all(),
            "form": AssistantQuestionForm(),
            "disclaimer": ai.DISCLAIMER,
            "page_title": "Health assistant",
        },
    )


@login_required
@require_POST
def ask(request):
    """AJAX endpoint — stores the exchange and returns the safe answer."""
    conversation_id = request.POST.get("conversation_id")
    if request.content_type == "application/json":
        try:
            payload = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"success": False, "error": "Invalid JSON"}, status=400)
        question = payload.get("question", "")
        conversation_id = payload.get("conversation_id", conversation_id)
    else:
        question = request.POST.get("question", "")

    form = AssistantQuestionForm({"question": question})
    if not form.is_valid():
        return JsonResponse(
            {
                "success": False,
                "error": "Please type a question (at least 2 characters).",
            },
            status=400,
        )

    if conversation_id:
        conversation = get_object_or_404(
            AssistantConversation, pk=conversation_id, user=request.user
        )
    else:
        conversation = _latest_conversation(request.user, question[:60])

    # Only today's recent questions in this authenticated user's selected chat.
    recent = conversation.messages.filter(
        role=AssistantMessage.Role.USER, created_at__date=timezone.localdate()
    ).order_by("-created_at", "-pk").values_list("content", flat=True)[:6]
    reply, meta = ai.answer(question, history=list(recent)[::-1], user=request.user)

    AssistantMessage.objects.create(
        conversation=conversation,
        role=AssistantMessage.Role.USER,
        content=question,
    )
    AssistantMessage.objects.create(
        conversation=conversation,
        role=AssistantMessage.Role.ASSISTANT,
        content=reply,
        provider=meta["provider"],
    )
    conversation.save(update_fields=["updated_at"])

    # Trim very old turns to keep the transcript small.
    extra = conversation.messages.count() - MAX_TURNS
    if extra > 0:
        ids = list(
            conversation.messages.order_by("created_at").values_list("pk", flat=True)[:extra]
        )
        AssistantMessage.objects.filter(pk__in=ids).delete()

    return JsonResponse(
        {
            "success": True,
            "answer": reply,
            "conversation_id": conversation.pk,
            "provider": meta["provider"],
            "guardrail": meta["guardrail"],
            "disclaimer": ai.DISCLAIMER,
        }
    )


@login_required
@require_POST
def new_conversation(request):
    AssistantConversation.objects.create(user=request.user, title="New conversation")
    return redirect("assistant")
