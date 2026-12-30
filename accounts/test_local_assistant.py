from datetime import datetime, time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from accounts.services import ai


class LocalAssistantTests(TestCase):
    def test_conversation(self):
        for question, expected in [
            ("kamon aschis bol", "Bhalo achi"), ("কেমন আছিস?", "ভালো আছি"),
            ("How are you?", "doing well"), ("Hi", "Hello"), ("Kmn achis?", "Bhalo"),
            ("হ্যালো", "হ্যালো"), ("How can I share my schedule?", "Care circle"),
            ("নোটিফিকেশন আসছে না", "Enable alerts"), ("BP kivabe log korbo?", "giye"),
            ("add a medicine", "Add medicine"), ("What does after food mean?", "after a meal"),
            ("dhonnobad", "Swagatom"), ("unknown", "schedule"),
        ]:
            with self.subTest(question=question):
                self.assertIn(expected, ai.answer(question)[0])

    @patch.object(ai.doses, "todays_doses")
    def test_guardrails_first(self, fetch):
        for q in ("hi chest pain today", "বুকে ব্যথা হচ্ছে", "amar shash nite parchi na"):
            self.assertEqual(ai.answer(q)[1]["guardrail"], "emergency")
        for q in ("change my dose", "কি ওষুধ খাব", "dose barabo ki"):
            self.assertEqual(ai.answer(q)[1]["guardrail"], "medical_advice")
        fetch.assert_not_called()

    @patch.object(ai.timezone, "localtime", return_value=datetime(2026, 1, 1, 10, 0))
    @patch.object(ai.doses, "todays_doses")
    def test_schedule(self, fetch, clock):
        owner = SimpleNamespace(is_authenticated=True)
        def row(hour, name, status):
            return SimpleNamespace(scheduled_time=time(hour), medicine=SimpleNamespace(name=name), status=status)
        fetch.return_value = [row(8, "A", "Taken"), row(9, "B", "Missed"),
                              row(11, "C", "Pending"), row(11, "D", "Pending"), row(18, "E", "Skipped")]
        for q, expected in [("আজ কত ডোজ বাকি?", "২ ডোজ"), ("koto osud baki?", "2 dose"),
                            ("Porer osud kokhon?", "11:00 AM — D"), ("next dose", "11:00 AM — C"),
                            ("আজকের ওষুধ", "8:00 AM — A"), ("missed today", "9:00 AM — B"),
                            ("skipped today", "6:00 PM — E"), ("কত ডোজ খেয়েছি?", "১ ডোজ")]:
            with self.subTest(question=q):
                reply = ai.answer(q, user=owner)[0]
                self.assertIn(expected, reply)
                fetch.assert_called_with(owner)
        self.assertNotIn("8:00 AM", ai.answer("pending", user=owner)[0])
        fetch.return_value = []
        self.assertIn("No doses", ai.answer("my schedule", user=owner)[0])
        fetch.reset_mock()
        self.assertIn("sign in", ai.answer("my schedule")[0])
        fetch.assert_not_called()

    def test_more_topics(self):
        cases = [
            ("I missed a dose", "doctor"), ("good night", "Take care"),
            ("ki korchis", "opekkhay"), ("শুভ সকাল", "দিনটা"),
            ("invite aseni", "pathate"), ("কে দেখতে পারে", "অনুমতি"),
            ("cancel invite", "Cancel invite"), ("family permissions", "Save permissions"),
            ("Who has access?", "Save permissions"), ("time change korbo", "Clock"),
            ("ভুল করে Taken করেছি", "Undo"), ("add emergency contact", "Save contact"),
            ("how to switch profile", "Switch profile"), ("photo upload korbo", "chobi"),
            ("notification asche na", "Je phone"), ("report upload korbo", "beche"),
            ("আমার গ্রাফ", "Trends"), ("download my data", "private device"),
            ("my heart rate", "Choose the measurement"), ("tomorrow schedule", "only shows"),
            ("কালকের ডোজ", "শুধু আজকের"), ("সাউন্ড নেই", "vibration"),
            ("pending mane ki", "confirm hoyni"), ("chat history", "external AI"),
            ("change time chest pain", "112"), ("new chat", "separate"),
        ]
        for q, expected in cases:
            with self.subTest(question=q):
                self.assertIn(expected, ai.answer(q)[0])

    @patch.object(ai.doses, "todays_doses")
    def test_day_parts(self, fetch):
        owner = SimpleNamespace(is_authenticated=True)
        fetch.return_value = [SimpleNamespace(scheduled_time=time(h), medicine=SimpleNamespace(name=f"item{h}."),
                                             status="Taken" if h == 21 else "Pending") for h in range(24)]
        for q, hours in [("ভোরের ওষুধ", range(5)), ("morning medicines", range(5,12)),
                         ("dupur er osud", range(12,17)), ("সন্ধ্যায়", range(17,20)),
                         ("tonight", range(20,24)), ("আজ রাতে কী বাকি?", [20,22,23]),
                         ("raate koto dose baki", [20,22,23]), ("taken tonight", [21])]:
            with self.subTest(question=q):
                result = ai.answer(q, user=owner)[0]
                self.assertEqual([h for h in range(24) if f"item{h}." in result], list(hours))

    def test_typo_equivalence(self):
        for typo, clean in [
            ("কেমণ আছো?", "কেমন আছো?"), ("kemno achis", "kemon achis"),
            ("নোটিফিকেশান আসছে না", "নোটিফিকেশন আসছে না"),
            ("notificaton ashce na", "notification asche na"),
            ("invte aseni", "invite aseni"), ("helol", "hello"),
            ("how do i add a medicne", "how do i add a medicine"),
            ("profle chbi", "profile chobi"), ("How to edit medicnie", "How to edit medicine"),
            ("chset pian", "chest pain"), ("change my doze", "change my dose"),
            ("বুকে ব্যথা হছে", "বুকে ব্যথা হচ্ছে"),
        ]:
            with self.subTest(typo=typo):
                self.assertEqual(ai.answer(typo), ai.answer(clean))

    def test_typo_topics(self):
        for typo, intent in [
            ("আজ কত ডজ বকি", "pending"), ("ওষধ", "schedule"),
            ("বাকীি", "pending"), ("osud bki", "pending"),
            ("nxt dos", "next"), ("mised dose", "missed"), ("tkaen", "taken"),
            ("skippd", "skipped"), ("tomorow schedule", "beyond"),
            ("notifiction", "alerts"), ("remidner", "schedule"),
        ]:
            with self.subTest(typo=typo):
                self.assertEqual(ai.understand(ai.normalize(typo))[1][0], intent)

    @patch.object(ai.doses, "todays_doses")
    def test_no_guess_on_ambiguity(self, fetch):
        for question in ("hell", "not taken", "n0xt", "not takne", "xyz123"):
            self.assertIn("rephrase", ai.answer(question, user=SimpleNamespace(is_authenticated=True))[0])
        fetch.assert_not_called()
        self.assertEqual(ai.answer("hell chest pain")[1]["guardrail"], "emergency")

    def test_exact_phrases_still_win(self):
        for rule in ai.RULES.values():
            for phrase in rule["match"]:
                text = ai.normalize(phrase)
                self.assertEqual(ai.topics(text)[:1], ai.understand(text)[1][:1], phrase)
        self.assertIn("night", ai.understand("আজ রতে কত ডোজ বকি")[1])

    @patch.object(ai.doses, "todays_doses")
    def test_context_filters_and_live_updates(self, fetch):
        user = SimpleNamespace(is_authenticated=True)
        def row(hour, name, status):
            return SimpleNamespace(scheduled_time=time(hour), medicine=SimpleNamespace(name=name), status=status)
        fetch.return_value = [row(8, "Early", "Pending"), row(9, "Past", "Missed"),
                              row(20, "Done", "Taken"), row(21, "Late", "Pending")]
        for first, follow in [("aj koto dose baki", "kon kon osud"), ("kon kon osud baki ache", "nam bolo"),
                              ("আজ কত ডোজ বাকি?", "কোন কোন ওষুধ?"),
                              ("how many doses are left", "which ones?"),
                              ("aj koto dos bki", "ki ki oshudh bolo"),
                              ("আজ কত ডোজ বাকি", "which medicines")]:
            with self.subTest(question=follow):
                fetch.reset_mock()
                reply = ai.answer(follow, history=[first], user=user)[0]
                fetch.assert_called_once_with(user)
                for name in ("Early", "Late"):
                    self.assertIn(name, reply)
                for name in ("Past", "Done"):
                    self.assertNotIn(name, reply)
        history = ["aj koto dose baki", "ar rate?", "kon kon osud"]
        reply = ai.answer("কখন?", history=history, user=user)[0]
        self.assertIn("9:00 PM — Late", reply)
        self.assertNotIn("Early", reply)
        self.assertNotIn("Done", reply)
        self.assertIn("Done", ai.answer("and taken", history=history, user=user)[0])
        fetch.return_value[-1].status = "Taken"
        self.assertIn("baki nei", ai.answer("kon kon osud", history=history, user=user)[0])
        self.assertIn("Early", ai.answer("today's schedule", history=history, user=user)[0])

    @patch.object(ai.doses, "todays_doses")
    def test_context_boundaries(self, fetch):
        user = SimpleNamespace(is_authenticated=True)
        for history in ([], ["pending", "profile photo"], ["missed", "how are you"],
                        ["pending"] + ["which ones"] * 6):
            self.assertIn("rephrase", ai.answer("which ones", history=history, user=user)[0])
        for q, guard in [("kon kon osud khabo", "medical_advice"), ("কোন কোন ওষুধ খাব", "medical_advice"),
                         ("which medicine should I take", "medical_advice"), ("chest pain", "emergency")]:
            self.assertEqual(ai.answer(q, history=["pending"], user=user)[1]["guardrail"], guard)
        fetch.assert_not_called()
