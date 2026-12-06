import unittest

from expert_choice import choose_and_adapt, fit_comics_layout, run_expert


class ComicsFitTests(unittest.TestCase):
    def test_preview_fits_the_whole_headline_in_the_artwork(self):
        title = "Un titolo completo, con tutte le parole, anche quando il fumetto si vede sul telefono"
        raw = "Titolo: " + title + "\n\nIl laboratorio presenta un prototipo fotonico."
        payload = choose_and_adapt(raw, "test", "6.1")
        card = run_expert(payload, preview=True)["html"]
        self.assertIn(title, card)
        self.assertIn('id="comic-bubble-fit"', card)
        self.assertIn("inset:41.5% 15% 40.5%", card)
        self.assertIn("text.getClientRects()", card)
        self.assertEqual(fit_comics_layout(card), card)
