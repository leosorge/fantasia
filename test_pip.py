import json
import re
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from expert_choice import refresh_kippu_card, render_kippu
from pager import save


QUESTIONS = [
    {"t": "Primo quesito ___", "o": {"A": "42", "B": "48"}, "answer": "A"},
    {"t": "Secondo quesito ___", "o": {"A": "18", "C": "24"}, "answer": "C"},
    {"t": "Terzo quesito ___", "o": {"A": "12", "B": "15", "C": "20"}, "answer": "B"},
]
LONG_TITLE = "Quanto ci vuole per un processore fotonico molto più veloce"
LEGACY = (
    '<html lang="it"><div id="coins">Buone 0</div>'
    '<footer><a href="https://example.com/articolo?foo=1&amp;bar=2">Materiale originale</a></footer>'
    '<script id="kippu-data" type="application/json">' + json.dumps(QUESTIONS) + '</script></html>'
)


class PipLayoutTests(unittest.TestCase):
    def test_title_and_question_screen_inside_game(self):
        rendered = render_kippu(LONG_TITLE, QUESTIONS)
        topic = unescape(re.search(r'<p class="subtitle">([^<]+)</p>', rendered)[1])
        self.assertLessEqual(len(topic), 35)
        self.assertTrue(topic.endswith("…"))
        self.assertLess(rendered.index('id="question-screen"'), rendered.index('<canvas'))
        for label in ('id="coins"', 'id="badCoins"', 'id="speed"', 'id="time"'):
            self.assertNotIn(label, rendered)
        self.assertIn("Risposte corrette: ", rendered)

    def test_refresh_updates_existing_cards_with_no_drive_and_preserves_data(self):
        card = {"key": "x", "title": LONG_TITLE, "position": 1, "format_code": "4",
                "format_label": "Game-PIP", "html": LEGACY, "output_language": "en"}
        state = {"slots": [card], "processed": {"x": True}}
        with TemporaryDirectory() as temp:
            save(state, temp)
            page = Path(temp, "docs/index.html").read_text()
            self.assertIn("question-screen", page)
        updated = card["html"]
        self.assertIn('<html lang="en">', updated)
        self.assertIn('foo=1&amp;bar=2', updated)
        preserved = re.search(r'<script id="kippu-data" type="application/json">([^<]+)</script>', updated)
        self.assertEqual(json.loads(preserved[1]), QUESTIONS)
        self.assertEqual(refresh_kippu_card(card), updated)
        self.assertEqual(card["title"], LONG_TITLE)
        self.assertEqual(card["key"], "x")

    def test_invalid_legacy_data_is_left_alone(self):
        card = {"html": LEGACY.replace('"B": "48"', '"D": "48"'), "title": LONG_TITLE}
        self.assertEqual(refresh_kippu_card(card), card["html"])
