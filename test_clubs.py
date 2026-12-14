import unittest

from app import app
from clubs import CLUBS, GROUPS, PROFILES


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

    def test_profiles_and_category_buttons(self):
        self.assertEqual(set(PROFILES["clubs"]), {club[0] for club in CLUBS})
        for group, members in GROUPS.items():
            buttons = self.ask(group + " clubs")["options"]
            for name, *_ in members:
                with self.subTest(name=name):
                    self.assertIn(name, buttons)
                    reply = self.ask(name)["response"]
                    self.assertIn("Category: " + group, reply)
                    self.assertIn(PROFILES["clubs"][name]["overview"], reply)
                    self.assertIn(PROFILES["year"], reply)
                    self.assertIn(PROFILES["source"], reply)
                    self.assertIn("How to join", reply)
                    self.assertNotIn("forms.gle", reply)
                    self.assertTrue(PROFILES["clubs"][name]["coordinators"])

    def test_coordinators(self):
        self.assertIn("Amrita Banerjee", self.ask("How do I join Ghungroo?")["response"])
        self.assertIn("Dwaipayan Sen", self.ask("HEGA coordinator")["response"])
        self.assertIn("Madhumita Chanda", self.ask("Who is in charge of DebSoc?")["response"])

    def test_other_topics(self):
        for query, intent in [("Computer science syllabus", "syllabus"), ("PYQ", "pyq"),
                              ("Exam routine", "exam_routine"), ("My subjects", "subjects")]:
            self.assertEqual(self.ask(query)["intent"], intent)
