import os
from collections import Counter
import unittest
from unittest.mock import patch

from editorial_titles import apply_editorial_title, title_run_mode


class TitleActivationTests(unittest.TestCase):
    def test_explicit_mode_and_fail_closed_default(self):
        for setting, expected in (("", "off"), ("mistyped", "off"), ("shadow", "shadow"), (" PUBLISH ", "publish")):
            with self.subTest(setting=setting), patch.dict(os.environ, {"FANTASIA_TITLE_MODE": setting}, clear=True):
                self.assertEqual(title_run_mode(), expected)

    @patch("editorial_titles.propose_title", return_value="Titolo candidato")
    def test_off_does_not_send_data_to_model(self, generate):
        payload, report = {"title": "Originale"}, Counter()
        apply_editorial_title(payload, [], report, "off")
        generate.assert_not_called()
        self.assertEqual(payload["title"], "Originale")
        self.assertEqual(report["mode_off"], 1)

    @patch("editorial_titles.propose_title", return_value="Titolo candidato")
    def test_shadow_never_applies_candidate(self, generate):
        payload, report = {"title": "Originale"}, Counter()
        apply_editorial_title(payload, [], report, "shadow")
        generate.assert_called_once()
        self.assertEqual(payload["title"], "Originale")
        self.assertEqual(report["titles_applied"], 0)

    @patch("editorial_titles.propose_title", return_value="Titolo candidato")
    def test_publish_applies_candidate(self, generate):
        payload, report = {"title": "Originale"}, Counter()
        apply_editorial_title(payload, [], report, "publish")
        generate.assert_called_once()
        self.assertEqual(payload["title"], "Titolo candidato")
        self.assertEqual(report["titles_applied"], 1)
