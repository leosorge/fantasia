import json
import re
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from expert_choice import choose_and_adapt, refresh_kippu_card, render_kippu, short_pip_topic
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
        rendered = render_kippu(LONG_TITLE, QUESTIONS, topic="Chip fotonici")
        topic = unescape(re.search(r'<p class="subtitle">([^<]+)</p>', rendered)[1])
        self.assertLessEqual(len(topic), 35)
        self.assertEqual(topic, "Chip fotonici")
        self.assertNotIn("…", topic)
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

    def test_explicit_and_automatic_topics_are_complete(self):
        self.assertEqual(short_pip_topic(LONG_TITLE), "Chip fotonici")
        self.assertEqual(short_pip_topic(LONG_TITLE, "Il chip ottico"), "Il chip ottico")
        self.assertEqual(short_pip_topic("Un titolo davvero molto lungo ma senza un argomento riconoscibile"), "")
        self.assertEqual(short_pip_topic(LONG_TITLE, "Un titolo copiato…"), "")

    def test_non_game_headline_is_not_truncated(self):
        headline = LONG_TITLE + " e come cambia il collegamento tra nodi di calcolo"
        payload = choose_and_adapt("Titolo: " + headline + "\n\nUna fonte completa.", "test", "1")
        self.assertEqual(payload["title"], headline)

    def test_explicit_pip_headline_is_used_in_feed_and_card(self):
        source = ("TITOLO\n" + LONG_TITLE + "\n\nTITOLO-BREVE\nLa prova del chip ottico\n\nTESTO\n"
                  "Il laboratorio conta 24 canali. I consumi scendono del 15%. Ha eseguito 8 prove controllate.")
        payload = choose_and_adapt(source, "test", "4")
        self.assertEqual(payload["title"], "La prova del chip ottico")
        self.assertEqual(payload["game_topic"], payload["title"])

    def test_invalid_legacy_data_is_left_alone(self):
        card = {"html": LEGACY.replace('"B": "48"', '"D": "48"'), "title": LONG_TITLE}
        self.assertEqual(refresh_kippu_card(card), card["html"])
