from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from expert_choice import choose_and_adapt, run_expert, update_legacy_3d
from pager import save


TITLE = 'Corpo del tempo: chip quantistico & 144 qubit'
OLD = ('<html lang="en"><section class="preview"><div class="description"><p>Nota &amp; scena.</p></div>'
       '<canvas id="view"></canvas><footer><a href="https://example.com/">Materiale originale</a></footer>'
       '</section><script id="settings" type="application/json">{"scene":"satellite"}</script></html>')


class ThreeDHeadingTests(unittest.TestCase):
    def test_published_and_preview_use_the_editorial_headline(self):
        for preview in (True, False):
            with self.subTest(preview=preview):
                payload = choose_and_adapt(f"Titolo: {TITLE}\n\nNota sulla scena.", "3D", "5.3")
                page = run_expert(payload, preview=preview)["html"]
                h = f'<h1 class="scene-title">{escape(TITLE)}</h1>'
                self.assertIn(h, page)
                self.assertLess(page.index(h), page.index('class="description"'))
                self.assertIn("font:700 26.67px/1.12 system-ui", page)

    def test_legacy_card_gets_heading_without_losing_source_or_settings(self):
        updated = update_legacy_3d(OLD, TITLE)
        self.assertIn(f'<h1 class="scene-title">{escape(TITLE)}</h1>', updated)
        self.assertIn('<html lang="en">', updated)
        self.assertIn("Nota &amp; scena.", updated)
        self.assertIn('href="https://example.com/"', updated)
        self.assertIn('{"scene":"satellite"}', updated)
        self.assertEqual(update_legacy_3d(updated, TITLE), updated)

    def test_save_updates_3d_card_in_place_and_marks_dot(self):
        original = {"key": "id", "position": 1, "format_code": "5.3", "format_label": "3D",
                    "title": TITLE, "html": OLD}
        state = {"slots": [original], "processed": {"id": True}}
        with TemporaryDirectory() as temp:
            save(state, temp)
            feed = json.loads(Path(temp, "docs/admin/feed.json").read_text())
            self.assertEqual((feed[0]["key"], feed[0]["title"]), ("id", TITLE))
            page = Path(temp, "docs/index.html").read_text()
        self.assertIn('scene-title', page)
        self.assertIn('<span class="category-dot-mark" aria-hidden="true"></span>', page)
        self.assertIn('.category-dot:hover + .category-tip', page)
        self.assertNotIn('.feed-card:hover .category-tip', page)
