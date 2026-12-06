import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from admin_ops import apply_request
from expert_choice import choose_and_adapt, run_expert
from test_admin_ops import FakeDrive


RAW = ("TITOLO\nTitolo di esempio\n\nFONTE\nhttps://example.com/articolo\n\n"
       "SOMMARIO\nTesto pubblicato.\n\nTESTO\nQuesto è il testo privato completo.\n\n"
       "FRASE-SINTESI\nUna nota che non fa parte del testo pubblicato.\n")


class AdminEditTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.drive = FakeDrive()
        self.key = "a" * 64
        self.drive.read = lambda item: self.drive.texts[item["id"]]
        self.drive.archived_text_item = lambda key: (
            {"version": "1", "id": key} if key in self.drive.texts else None)
        self.drive.archive_text(self.key, RAW)
        card = run_expert(choose_and_adapt(RAW, "news", "1")) | {
            "key": self.key, "position": 2, "published_on": "2026-12-01", "source_archived": True}
        other = card | {"key": "b" * 64, "position": 1}
        self.root.joinpath("state_12.json").write_text(json.dumps(
            {"slots": [other, card], "processed": {self.key: True, other["key"]: True}}))
        self.request = {"action": "edit", "key": self.key, "id": str(uuid4())}

    def apply(self, **fields):
        apply_request(self.drive, self.root, self.request | fields)
        state = json.loads(self.root.joinpath("state_12.json").read_text())
        feed_path = self.root / "docs/admin/feed.json"
        return state["slots"], feed_path.read_text() if feed_path.exists() else None

    def test_title_and_text_update_in_place_without_exposing_source(self):
        slots, feed = self.apply(title="Titolo rivisto", summary="Nuovo testo pubblico & verificato")
        slots_again, _ = self.apply(title="Titolo rivisto", summary="Nuovo testo pubblico & verificato")
        self.assertEqual(slots_again, slots)
        self.assertEqual(len(slots), 2)
        card = slots[1]
        self.assertEqual((card["position"], card["published_on"]), (2, "2026-12-01"))
        self.assertEqual(card["title"], "Titolo rivisto")
        self.assertEqual(json.loads(feed)[1]["published_news_text"], "Nuovo testo pubblico & verificato")
        self.assertNotIn("testo privato", feed)
        revised = self.drive.texts[card["key"]]
        self.assertIn("Questo è il testo privato completo.", revised)
        self.assertIn("https://example.com/articolo", revised)
        self.assertEqual(self.drive.texts[self.key], RAW)
        records = [json.loads(body) for k, body in self.drive.texts.items() if k.startswith("fantasia-titoli-")]
        self.assertTrue(any(row["origin"] == "backoffice" and row["before"] == "Titolo di esempio"
                            and row["after"] == "Titolo rivisto" for row in records))

    def test_edit_summary_only_keeps_title_and_avoids_learning(self):
        slots, _ = self.apply(summary="Nuovo testo pubblico")
        self.assertEqual(slots[1]["title"], "Titolo di esempio")
        self.assertFalse(any('"origin": "backoffice"' in text for text in self.drive.texts.values()))

    def test_rejects_heading_insertion_and_stale_target(self):
        with self.assertRaises(ValueError):
            self.apply(summary="Nuovo sommario\n\nTESTO\nTitolo nascosto")
        with self.assertRaises(ValueError):
            self.apply(key="c" * 64, title="Non aggiornare")

    def test_replaces_existing_from_full_editor_without_adding_a_card(self):
        news = RAW + "\nCAROUSEL\n\nQWATDOKU\n"
        with patch("admin_ops.translate_payload"):
            slots, _ = self.apply(action="publish", replace=True, format="1", language="it",
                                  text=news.replace("Titolo di esempio", "Titolo dall’editor completo"))
        self.assertEqual(len(slots), 2)
        self.assertEqual(slots[1]["position"], 2)
        self.assertEqual(slots[1]["title"], "Titolo dall’editor completo")
