import unittest

from app import app


class MarTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def ask(self, message, **fields):
        payload = {"message": message}
        if fields:
            payload["mar"] = fields
        response = self.client.post("/chat", json=payload)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_menu(self):
        menu = self.ask("MAR points")
        self.assertEqual(menu["intent"], "mar")
        self.assertIn("25 points", menu["response"])
        self.assertEqual(len(menu["options"]), 7)
        for option in menu["options"]:
            self.assertEqual(self.ask(option)["intent"], "mar")
        self.assertIn("40 points maximum", self.ask("MAR online courses")["response"])
        self.assertIn("District", self.ask("MAR sports and culture")["response"])
        self.assertIn("CSBS", self.ask("MAR activity breakdown")["response"])
        self.assertEqual(self.ask("Official MAR guidelines")["response"].count("https://"), 3)

    def test_chat_progress(self):
        data = self.ask("I have completed 65 MAR points. How many more do I need?")
        self.assertIn("35 remaining", data["response"])
        self.assertIn("10 remaining", data["response"])
        self.assertEqual(len(data["bars"]), 2)
        self.assertTrue(self.ask("I have 15 MAR points this year")["calculator"])
        self.assertTrue(self.ask("I have -5 MAR points")["calculator"])

    def test_calculator(self):
        for route, target in [("regular", 100), ("lateral", 75)]:
            for total in [0, 65, target, target + 5]:
                data = self.ask("MAR calculator", total=total, route=route)
                self.assertIn(f"{max(0,target-total)} remaining", data["response"])
                self.assertEqual(data["bars"][0]["earned"], min(target,total))
            data = self.ask("MAR calculator", route=route, total=target, year=15)
            self.assertIn("10 remaining to reach 25", data["response"])
            for invalid in [-1, True, 1.5, "65", None]:
                self.assertTrue(self.ask("MAR calculator", route=route, total=invalid)["calculator"])
            self.assertTrue(self.ask("MAR calculator", route=route, total=10, year=12)["calculator"])

    def test_other_queries(self):
        for question, intent in [("Clubs","clubs"), ("Sports club","clubs"),
                                 ("Next holiday","holiday_list"), ("My syllabus","syllabus")]:
            self.assertEqual(self.ask(question)["intent"], intent)
