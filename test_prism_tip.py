from html import unescape
import re
import unittest

from expert_choice import choose_and_adapt, refresh_prism_excerpt, run_expert
from pager import render_page


def excerpt(html):
    return unescape(re.search(r"<blockquote>([^<]*)</blockquote>", html)[1])


class PrismAndTooltipTests(unittest.TestCase):
    def test_limit_applies_to_long_quoted_excerpt_but_not_title(self):
        title = "Un titolo completo per la scheda Prism, anche quando supera i limiti abituali del corpo"
        quote = " ".join(["Dati & misure"] * 20)
        payload = choose_and_adapt(f"Titolo: {title}\n\n«{quote}»", "prova", "6.2")
        card = run_expert(payload)
        self.assertEqual(card["title"], title)
        self.assertIn(f"<title>{title}</title>", card["html"])
        self.assertLessEqual(len(excerpt(card["html"])), 150)

    def test_short_and_full_quotes_use_the_same_font(self):
        for text in ("Citazione breve.", " ".join(["Dati & misure"] * 20)):
            payload = choose_and_adapt(f"Titolo: Il titolo resta intero\n\n«{text}»", "prova", "6.2")
            rendered = run_expert(payload)["html"]
            self.assertIn('id="prism-fixed-type"', rendered)
            self.assertIn(".quote.prism blockquote{font:800 22px/1.04 Arial,sans-serif", rendered)
            self.assertLessEqual(len(excerpt(rendered)), 150)
            self.assertEqual(refresh_prism_excerpt(rendered), rendered)

    def test_existing_prism_is_shortened_without_treating_html_entities_as_length(self):
        content = "&amp;" * 152
        old = f'<title>Non toccare</title><main class="quote prism"><blockquote>{content}</blockquote></main>'
        new = refresh_prism_excerpt(old)
        self.assertLessEqual(len(excerpt(new)), 150)
        self.assertIn("<title>Non toccare</title>", new)
        self.assertEqual(refresh_prism_excerpt(new), new)
        unaffected = old.replace('class="quote prism"', 'class="quote beatles"')
        self.assertEqual(refresh_prism_excerpt(unaffected), unaffected)

    def test_tooltip_is_tied_to_dot_and_not_whole_card(self):
        card = {"position": 1, "key": "id", "format_code": "6.2", "format_label": "Prism",
                "title": "Crittografia", "html": "<p>Citazione</p>", "categories": ["Applicazioni di utenti"]}
        page = render_page([card], groups={})
        self.assertRegex(page, r'<button class="category-dot"[^>]+aria-describedby="category-1"')
        self.assertIn('role="tooltip" id="category-1">Prism / Applicazioni di utenti</p>', page)
        self.assertIn('.category-dot:hover + .category-tip', page)
        self.assertNotIn('.feed-card:hover .category-tip', page)
        self.assertNotIn('.feed-card:focus-within .category-tip', page)
