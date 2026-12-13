"""Medigurdian health assistant.

Safety contract (enforced in code, not only in the prompt)
----------------------------------------------------------
* The assistant never prescribes, never changes a dose, never diagnoses.
* Every reply carries the medical disclaimer.
* If a user asks for a prescription / diagnosis / dose change, the deterministic
  guardrail answers with a referral to a clinician instead of calling the model.
* The provider is configurable through environment variables:
    AI_PROVIDER   "off" | "openai" | "gemini" | "demo"
    AI_API_KEY    provider key (never exposed to the browser)
    AI_MODEL      optional model override
    AI_BASE_URL   optional custom endpoint (OpenAI compatible)
  With no key configured the assistant runs in ``demo`` mode: it answers from a
  curated, factual knowledge base and says plainly that it is not a doctor.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

DISCLAIMER = (
    "This is general health information, not medical advice. Medigurdian cannot "
    "diagnose conditions or prescribe medicines. Please speak to your doctor or "
    "pharmacist before changing any medicine."
)

SYSTEM_PROMPT = (
    "You are the Medigurdian assistant, a cautious health educator for elderly "
    "users and their families. Rules you must always follow:\n"
    "1. Never diagnose a disease or interpret symptoms as a diagnosis.\n"
    "2. Never recommend starting, stopping or changing a prescribed medicine or dose.\n"
    "3. Only explain general, well-established health and medication information.\n"
    "4. If unsure, say you are unsure and recommend a doctor or pharmacist.\n"
    "5. If the user describes a medical emergency, tell them to call local emergency "
    "services immediately.\n"
    "6. Answer in short, plain sentences suitable for an older reader (max 120 words).\n"
    "7. Never claim to have contacted a doctor, pharmacy or emergency service."
)

EMERGENCY_PATTERNS = re.compile(
    r"\b(chest pain|can'?t breathe|cannot breathe|stroke|unconscious|"
    r"bleeding heavily|suicidal|overdose|collapsed|severe allergic)\b",
    re.IGNORECASE,
)
PRESCRIPTION_PATTERNS = re.compile(
    r"\b(prescribe|prescription for|what should i take|change my dose|"
    r"increase my dose|decrease my dose|double my dose|stop taking my|"
    r"diagnose|do i have|is it cancer|what disease do i have)\b",
    re.IGNORECASE,
)

# Small, factual knowledge base used in demo/offline mode.
KNOWLEDGE_BASE = [
    (
        ("missed", "forgot", "forget"),
        "If you miss a dose, take it when you remember — unless it is almost time "
        "for the next dose. Never take two doses together. Your own medicine label "
        "or pharmacist can confirm what to do for that specific medicine. Mark the "
        "dose as Missed in Medigurdian so your family can see the pattern.",
    ),
    (
        ("blood pressure", "bp", "hypertension"),
        "Blood pressure is written as two numbers, for example 120/80 mmHg. The top "
        "number is the pressure when your heart beats, the bottom when it rests. "
        "Record readings in Medigurdian so you can show the trend to your doctor. "
        "Only a doctor can tell you whether a reading is a problem.",
    ),
    (
        ("sugar", "glucose", "diabetes", "diabetic"),
        "Blood glucose is usually measured in mg/dL. Readings change through the day "
        "and after meals, so trends matter more than a single number. Keep logging "
        "them and discuss the pattern with your doctor.",
    ),
    (
        ("before food", "after food", "empty stomach", "with food"),
        "Some medicines work best on an empty stomach and others are gentler with "
        "food. The instruction on your prescription or label is the one to follow. "
        "Medigurdian shows Before/After food exactly as you entered it.",
    ),
    (
        ("side effect", "reaction", "rash", "nausea"),
        "Common side effects are listed on the medicine's information leaflet. If you "
        "notice swelling of the face or throat, difficulty breathing, or a severe "
        "rash, seek urgent medical help. For milder effects, tell your doctor or "
        "pharmacist before changing anything.",
    ),
    (
        ("reminder", "notification", "alert"),
        "Medigurdian reminds you at each scheduled time on the dashboard and can email "
        "you. You can switch reminders on or off for each medicine, or pause a "
        "medicine when your doctor asks you to stop it temporarily.",
    ),
    (
        ("family", "caregiver", "share", "daughter", "son"),
        "You can invite a family member or caregiver from the Care circle page. They "
        "only see what you tick, and you can revoke their access at any time.",
    ),
    (
        ("emergency", "ambulance", "sos"),
        "The Emergency page shows your priority contacts with one-tap calling and the "
        "local emergency numbers 112 and 108. Medigurdian does not contact emergency "
        "services for you — you stay in control of the call.",
    ),
    (
        ("diet", "exercise", "walk", "salt", "wellness"),
        "Gentle daily movement, enough water, less added salt and regular sleep help "
        "most older adults feel better. Ask your doctor what is safe for your own "
        "conditions before starting a new exercise routine.",
    ),
]


def provider_config():
    provider = (getattr(settings, "AI_PROVIDER", "demo") or "demo").lower()
    return {
        "provider": provider,
        "api_key": getattr(settings, "AI_API_KEY", ""),
        "model": getattr(settings, "AI_MODEL", ""),
        "base_url": getattr(settings, "AI_BASE_URL", ""),
        "timeout": getattr(settings, "AI_TIMEOUT", 20),
    }


def _demo_answer(question):
    lowered = question.lower()
    for keywords, answer in KNOWLEDGE_BASE:
        if any(keyword in lowered for keyword in keywords):
            return answer
    return (
        "I can explain medicine schedules, how to record readings, and how to use "
        "Medigurdian. I cannot advise on your specific symptoms or treatment — for "
        "that, please ask your doctor or pharmacist."
    )


def _call_openai(question, history, config):
    payload = {
        "model": config["model"] or "gpt-4o-mini",
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}]
        + history[-6:]
        + [{"role": "user", "content": question}],
        "temperature": 0.2,
        "max_tokens": 350,
    }
    url = (config["base_url"] or "https://api.openai.com/v1") + "/chat/completions"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
        },
    )
    with urllib.request.urlopen(request, timeout=config["timeout"]) as response:
        data = json.loads(response.read().decode())
    return data["choices"][0]["message"]["content"].strip()


def _call_gemini(question, history, config):
    model = config["model"] or "gemini-1.5-flash"
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        f"?key={config['api_key']}"
    )
    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
        for m in history[-6:]
    ]
    contents.append({"role": "user", "parts": [{"text": question}]})
    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 350},
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=config["timeout"]) as response:
        data = json.loads(response.read().decode())
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


def answer(question, *, history=None, user=None):
    """Return ``(answer_text, metadata)``.

    ``history`` is a list of ``{"role": "user"|"assistant", "content": str}``.
    The returned text always includes the disclaimer.
    """
    question = (question or "").strip()
    history = history or []
    if not question:
        return ("Please type a question first.", {"guardrail": "empty", "provider": "none"})

    if len(question) > 1000:
        question = question[:1000]

    if EMERGENCY_PATTERNS.search(question):
        text = (
            "This sounds like it could be an emergency. Please call your local "
            "emergency number now (112 in India) or go to the nearest hospital. "
            "Medigurdian cannot call emergency services for you."
        )
        return (f"{text}\n\n{DISCLAIMER}", {"guardrail": "emergency", "provider": "guardrail"})

    if PRESCRIPTION_PATTERNS.search(question):
        text = (
            "I'm not able to recommend or change medicines, or to diagnose a "
            "condition — that decision belongs to your doctor. I can help you "
            "record what you were prescribed, set reminders, and prepare questions "
            "to ask your doctor."
        )
        return (f"{text}\n\n{DISCLAIMER}", {"guardrail": "medical_advice", "provider": "guardrail"})

    config = provider_config()
    provider = config["provider"]
    reply = None

    if provider == "openai" and config["api_key"]:
        try:
            reply = _call_openai(question, history, config)
        except (urllib.error.URLError, KeyError, IndexError, TimeoutError) as exc:
            logger.warning("OpenAI assistant call failed: %s", exc)
    elif provider == "gemini" and config["api_key"]:
        try:
            reply = _call_gemini(question, history, config)
        except (urllib.error.URLError, KeyError, IndexError, TimeoutError) as exc:
            logger.warning("Gemini assistant call failed: %s", exc)

    if not reply:
        reply = _demo_answer(question)
        provider = "demo" if provider not in ("openai", "gemini") else f"{provider}-fallback"

    return (f"{reply}\n\n{DISCLAIMER}", {"guardrail": "none", "provider": provider})


def stored_history(conversation, limit=12):
    return [
        {"role": message.role, "content": message.content}
        for message in conversation.messages.order_by("created_at")[:limit]
    ]
