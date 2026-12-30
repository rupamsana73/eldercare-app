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
