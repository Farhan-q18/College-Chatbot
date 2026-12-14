import unittest

from app import app
from clubs import CLUBS, GROUPS


class ClubTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def ask(self, message):
        response = self.client.post("/chat", json={"message": message})
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_directory(self):
        result = self.ask("How many clubs are there?")
        self.assertIn(f"{len(CLUBS)} clubs", result["response"])
        self.assertIsNone(result["needs"])
        for option in result["options"]:
            members = CLUBS if option == "View all clubs" else GROUPS[option.removesuffix(" clubs")]
            reply = self.ask(option)["response"]
            self.assertEqual(reply.count("\u2022"), len(members))
            for name, focus, *_ in members:
                self.assertIn(f"{name} \u2014 {focus}", reply)

    def test_lookup(self):
        for name, focus, *_ in CLUBS:
            with self.subTest(name=name):
                self.assertIn(focus, self.ask("Tell me about " + name)["response"])
        for query, name in [("dance club", "Ghungroo"), ("debating club", "DebSoc"),
                            ("I like singing", "Resonance"), ("environment club", "HEGA"),
                            ("coding club", "Geeks United"), ("HFC", "Heritage Fashion Club")]:
            self.assertIn(name, self.ask(query)["response"])

    def test_other_topics(self):
        for query, intent in [("Computer science syllabus", "syllabus"), ("PYQ", "pyq"),
                              ("Exam routine", "exam_routine"), ("My subjects", "subjects")]:
            self.assertEqual(self.ask(query)["intent"], intent)
