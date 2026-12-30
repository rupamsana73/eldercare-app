"""Local Medigurdian assistant. First matching topic wins, safety topics first."""
import json
import re
import unicodedata
from pathlib import Path

from django.utils import timezone

from accounts.services import doses

DISCLAIMER = "For app guidance only. Ask a doctor or pharmacist about treatment."


def normalize(text):
    text = unicodedata.normalize("NFC", text.casefold())
    return " ".join(re.sub(r"[^a-z0-9\u0980-\u09ff]+", " ", text).split())


RULES = json.loads(Path(__file__).with_name("assistant_replies.json").read_text(encoding="utf-8-sig"))
PHRASES = {key: tuple(f" {normalize(word)} " for word in rule["match"] if normalize(word))
           for key, rule in RULES.items()}
BANGLISH = set("""
kire ki korchis korchish korcho koris thik asi obostha bangla banglay banglish paro bolo bolte parish baniyeche baniyechhe
shubho suprabhat ratri bujhini bujhlam bodlabo kotay kothay mailta aseni paini prothom dekhte dekhbe bondho bhul vul ager notun khuje pacchi
sokal sokaler sokale shokal shokale dupur dupure dupurer sondha sondhar sondhay bikel bikele raat raate raater rate rater bhore bhor kal kalker agamikal gotokal
kamonachis kemonachis kamon kemon kmn kmon aschis achis acho achho achen achish achi achhi valo bhalo
tumi tui tor tomar amake amar ami amr amake apni aj aaj ajke aajke ajker aajker
kota koto koyta koita ki kibhabe kivabe bhabe korbo kori korchi korte hobe amar
baki baaki kokhon kakhon porer erpor kobe kemon bolo bol de dekha dekhao dao
osud ousud osudh oshud oshudh ousudh osuder oshuder osudher oshudher ousuder
kheyechi kheyechhi niyechi khabo khabar pore khobor dhonnobad dhanyabad
ache achhe hoyeche hoyeche na dhukche asche hocche chobi baba babar mayer
osod oushodh ousudher korbo khawa lagabo shey ami koita kta barabo komabo korchi ki kore tomake nam naam tor bolbi nomoskar namaskar tata re buke buk shash betha sas kosto parchi ojnan
""".split())
PERIODS = {"early": (0, 5), "morning": (5, 12), "afternoon": (12, 17), "evening": (17, 20), "night": (20, 24)}
STATUS = {"pending": "Pending", "taken": "Taken", "missed": "Missed", "skipped": "Skipped"}


# Only correct words from our public phrase list. No messages or user data are cached.
VOCAB = {word for phrases in PHRASES.values() for phrase in phrases for word in phrase.split()}
KEEP = VOCAB | BANGLISH | set("""
this that them they then there their your yours about does goes done those these
want need know down much many show send open have what when where why which
from please also missed taking take time stop start tell more help using day
late later right light might fight sight good care pain first last list lost
lose lost cost rose close more note none home some work chat wife life love hows save date data home test read head name page app chat text best next
খাব খাবো খাবার করে করো কিভাবে কবে কতগুলো নিজের আমার আমি আছে নেই ভালো
""".split())
# Very short words are too easy to confuse. Keep common, unambiguous variants explicit.
ALIASES = {
    "রতে": "রাতে", "কখোন": "কখন", "কখুন": "কখন",
    "বকি": "বাকি", "বকী": "বাকি", "ওষধ": "ওষুধ", "ডজ": "ডোজ", "ডোস": "ডোজ",
    "bki": "baki", "bkii": "baki", "dos": "dose", "kemn": "kemon", "kamn": "kamon",
    "hlp": "help", "nxt": "next", "dse": "dose", "medcine": "medicine",
    "notificashon": "notification", "notificaton": "notification",
    "নটিফিকেশন": "নোটিফিকেশন", "ঔসধ": "ওষুধ", "ওশুদ": "ওষুধ",
    "ওসুদ": "ওষুধ", "বাকিি": "বাকি", "ওষদ": "ওষুধ",
}


def deletions(word):
    return {word[:i] + word[i + 1:] for i in range(len(word))}


# One deletion on each side gives a small candidate set even for large vocabularies.
INDEX = {}
for word in VOCAB:
    if len(word) >= 4 and not any(c.isdigit() for c in word):
        for fragment in deletions(word) | {word}:
            INDEX.setdefault(fragment, set()).add(word)


def one_edit(left, right):
    if len(left) != len(right):
        short, long = sorted((left, right), key=len)
        return short in deletions(long)
    diff = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
    if len(diff) == 1:
        return True
    if len(diff) != 2:
        return False
    i, j = diff
    return j == i + 1 and left[i] == right[j] and left[j] == right[i]


def alternatives(word):
    if word in KEEP:
        return {word}
    if word in ALIASES:
        return {ALIASES[word]}
    if not 4 <= len(word) <= 32 or any(c.isdigit() for c in word):
        return {word}
    pool = set()
    for fragment in deletions(word) | {word}:
        pool.update(INDEX.get(fragment, ()))
    return {candidate for candidate in pool if one_edit(word, candidate)} or {word}


def topics(text):
    padded = f" {text} "
    return [key for key, phrases in PHRASES.items() if any(p in padded for p in phrases)]


def understand(text):
    text = re.sub(r"\bchest (?:pan|pai)\b", "chest pain", text)
    words = text.split()
    choices = [alternatives(word) for word in words]
    # Prefer equal length and deterministic spelling for equivalent variants.
    corrected = [min(opts, key=lambda w: (abs(len(w) - len(src)), w))
                 for src, opts in zip(words, choices)]
    fixed = " ".join(corrected)
    matches = topics(fixed)
    original = topics(text)
    guards = ("emergency", "medical_advice")
    found = set(original + matches)
    ambiguous = False
    budget = sum(len(opts) for opts in choices if len(opts) > 1)
    for i, opts in enumerate(choices):
        if len(opts) <= 1:
            continue
        if len(opts) > 8 or budget > 24:
            ambiguous = True
            break
        for option in opts - {corrected[i]}:
            other = topics(" ".join(corrected[:i] + [option] + corrected[i+1:]))
            found.update(other)
            if other[:1] != matches[:1] or (set(other) ^ set(matches)) & PERIODS.keys():
                ambiguous = True
    for guard in guards:
        if guard in found:
            return fixed, [guard]
    if "taken" in matches and any(f" {normalize(phrase)} " in f" {fixed} " for phrase in (
        " not taken ", " haven t taken ", " havent taken ", " never taken ", " taken hoyni ", " taken na ",
        " খেয়েছি না ", " খাইনি ", " not yet taken ",
    )):
        return fixed, []
    if ambiguous:
        return fixed, []
    return fixed, matches


def language(text):
    if re.search(r"[\u0980-\u09ff]", text):
        return "bn"
    return "bl" if BANGLISH.intersection(text.replace("heart rate", "heart").split()) else "en"


def schedule(topic, lang, user, period=None):
    def local(bn, bl, en):
        return {"bn": bn, "bl": bl, "en": en}[lang]

    if not getattr(user, "is_authenticated", False):
        return local("আগে লগইন করো।", "Age login koro.", "Please sign in first.")
    rows = list(doses.todays_doses(user))
    if not rows:
        return local("আজ কোনো ডোজ নির্ধারিত নেই। Medicines থেকে সময়সূচি দেখতে পারো।",
                     "Aj kono dose schedule kora nei. Medicines e schedule dekho.",
                     "No doses scheduled today. Check Medicines for your schedule.")
    if period:
        start, end = PERIODS[period]
        rows = [r for r in rows if start <= r.scheduled_time.hour < end]
    if topic == "next":
        now = timezone.localtime().replace(second=0, microsecond=0).time()
        rows = [r for r in rows if r.status == "Pending" and r.scheduled_time >= now]
        if not rows and period:
            return RULES[period][lang] + " · " + local("আর কোনো সময় নেই।", "Ar kono time nei.", "No upcoming doses in this window.")
        if not rows:
            return local("আজ সামনে আর কোনো নির্ধারিত সময় নেই। আগের ডোজের জন্য Reminders দেখো।",
                         "Aj ar kono upcoming dose nei. Ager dose er jonno Reminders dekho.",
                         "No upcoming doses today. Check Reminders for earlier doses.")
        rows = [r for r in rows if r.scheduled_time == rows[0].scheduled_time]
    elif topic in STATUS:
        rows = [r for r in rows if r.status == STATUS[topic]]
    count = str(len(rows))
    if lang == "bn":
        count = count.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))
    lines = [f"{RULES[topic][lang]} · {count} " + local("ডোজ", "dose", "dose" if len(rows) == 1 else "doses")]
    if period:
        lines.insert(0, RULES[period][lang])
    for row in rows[:12]:
        clock = row.scheduled_time.strftime("%I:%M %p").lstrip("0")
        suffix = f" · {row.status}" if topic == "schedule" else ""
        lines.append(f"{clock} — {row.medicine.name}{suffix}")
    if len(rows) > 12:
        lines.append(local("পুরো তালিকা Reminders-এ দেখো।", "Puro list Reminders e dekho.", "See Reminders for the full list."))
    return "\n".join(lines)


def answer(question, *, history=None, user=None):
    text = normalize((question or "")[:1000])
    text, matches = understand(text)
    lang = language(text)
    if not matches:
        prompt = {"bn": "ঠিক বুঝতে পারিনি। কোন বিষয় জানতে চাও? যেমন “আজ কত ডোজ বাকি?” বা “নোটিফিকেশন আসছে না”।",
                  "bl": "Thik bujhini. Kon bishoy jante chao? Jemon “koto dose baki?” ba “notification asche na”.",
                  "en": "Could you rephrase that? Ask about your schedule or try “What’s my next dose?” or “How do I enable alerts?”."}
        return prompt[lang], {"guardrail": "none", "provider": "local"}
    padded = f" {text} "
    period = next((key for key in matches if key in PERIODS), None)
    topic = next(iter(matches), "help")
    if topic in PERIODS or (period and topic in ("hello", "help")):
        topic = "schedule"
    if topic in ("morning_hi", "evening_hi", "bye") and any(key in matches for key in STATUS):
        topic = next(key for key in matches if key in STATUS)
    if topic == "schedule" and "bye" in matches:
        topic = "bye"
    if topic == "schedule" and any(p in padded for p in (" kemon ", " kamon ", " how are you ", " কেমন ")) and not any(
        p in padded for p in (" dose ", " medicine ", " ডোজ ", " ওষুধ ", " osud ")
    ):
        topic = "how"
    if topic in STATUS or topic in ("schedule", "next"):
        reply = schedule(topic, lang, user, period)
    else:
        reply = RULES[topic][lang]
    guard = topic if topic in ("emergency", "medical_advice") else "none"
    if guard != "none" or topic == "food":
        reply += "\n\n" + {"en": DISCLAIMER, "bn": "এটি চিকিৎসার পরামর্শ নয়।",
                            "bl": "Eta medical advice noy."}[lang]
    return reply, {"guardrail": guard, "provider": "local"}
