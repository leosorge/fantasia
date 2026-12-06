import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from admin_ops import apply_request


class FakeDrive:
    def __init__(self):
        self.texts = {}

    def archive_text(self, key, content):
        self.texts[key] = content

    def archived_text_item(self, key):
        return {"version": "1"} if key in self.texts else None

    def archive(self, *_):
        raise AssertionError("Il test non deve espellere schede")


class AdminPublishTests(unittest.TestCase):
    def publish(self, original_code, target_code, language="it"):
        drive = FakeDrive()
        key = "a" * 64
        source = ("TITOLO\nTitolo corretto\n\nTESTO\nL'articolo presenta un prototipo fotonico.\n\n"
                  "FRASE-SINTESI\nUna guida d’onda trasporta la luce.\n\n"
                  "QWATDOKU\nTitolo: Titolo corretto\n" +
                  "".join(f"{i}: Svolta distinta numero {i}\n" for i in range(1, 9)) +
                  "Decisivo: 2\nVerdetto: Regge\n")
        original = {"key": key, "title": "Titolo iniziale", "format_code": original_code,
                    "format_label": "Precedente", "html": "<p>Originale</p>"}
        request = {"action": "publish", "id": str(uuid4()), "key": key,
                   "text": source, "format": target_code, "language": language}
        with TemporaryDirectory() as temp, patch("admin_ops.translate_payload"):
            root = Path(temp)
            (root / "state_12.json").write_text(json.dumps({"slots": [original], "processed": {key: True}}))
            apply_request(drive, root, request)
            feed = json.loads((root / "docs/admin/feed.json").read_text())
        self.assertEqual(len(feed), 2)
        self.assertEqual(feed[0]["output_language"], language)
        self.assertEqual(feed[0]["format_code"], target_code)
        self.assertEqual(feed[1]["key"], key)
        return [json.loads(body) for k, body in drive.texts.items() if k.startswith("fantasia-titoli-")]

    def test_publishes_qwatdoku_and_archives_revision(self):
        records = self.publish("7", "7")
        revision = next(row for row in records if row["origin"] == "backoffice")
        self.assertEqual((revision["format"], revision["before"], revision["after"]),
                         ("7", "Titolo iniziale", "Titolo corretto"))

    def test_preserves_quote_variant(self):
        records = self.publish("6.1", "6.1")
        self.assertTrue(any(row["origin"] == "backoffice" and row["format"] == "6.1"
                            for row in records))

    def test_does_not_learn_from_a_format_change_or_translation(self):
        for old, new, lang in [("1", "6.1", "it"), ("6.1", "6.1", "en")]:
            with self.subTest(old=old, new=new, lang=lang):
                self.assertFalse(any(row["origin"] == "backoffice"
                                     for row in self.publish(old, new, lang)))
