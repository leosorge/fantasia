import unittest

from editorial_titles import select_title_examples


def correction(before, after, code="1", origin="backoffice"):
    return {"before": before, "after": after, "format": code, "origin": origin}


class RerankingTests(unittest.TestCase):
    def test_title_match_beats_more_generic_body_overlap(self):
        article = {"format_code": "1", "title": "Chip fotonico per inferenza",
                   "plain": "Il rapporto cita consumi batterie riciclo produzione e litio."}
        broad = correction("Produzione litio batterie", "Riciclo batterie e consumi")
        focused = correction("Il chip fotonico", "Un chip fotonico ottimizza l’inferenza")
        picked = select_title_examples(article, [broad, focused])
        self.assertEqual(picked, [focused, broad])

    def test_no_examples_when_only_stopwords_or_one_body_term_match(self):
        article = {"format_code": "1", "title": "Come funziona il qubit",
                   "plain": "L’elettronica controlla la trappola a ioni."}
        unrelated = [
            correction("Come cambia lo storage", "Il nuovo storage a oggetti"),
            correction("La trappola per la polvere", "Nuova trappola per la casa"),
            correction("Qubit a ioni", "Qubit e trappola ottica", code="2"),
            correction("Qubit a ioni", "Qubit e trappola ottica", origin="baseline"),
        ]
        self.assertEqual(select_title_examples(article, unrelated), [])

    def test_prefers_confirmed_correction_and_deduplicates_output(self):
        article = {"format_code": "1", "title": "L’inferenza fotonica accelera",
                   "plain": "Il dimostratore ottico riduce la latenza."}
        seed = correction("Inferenza fotonica", "Inferenza fotonica a bassa latenza", origin="seed")
        formal = correction("Inferenza fotonica", "Inferenza fotonica a bassa latenza")
        self.assertEqual(select_title_examples(article, [seed, formal]), [formal])

    def test_body_can_supply_meaningful_evidence_when_headline_is_generic(self):
        article = {"format_code": "1", "title": "Dal laboratorio al mercato",
                   "plain": "La fotonica applicata alla crittografia apre nuove prospettive."}
        relevant = correction("Fotonica e crittografia", "Crittografia fotonica nei data center")
        self.assertEqual(select_title_examples(article, [relevant]), [relevant])

    def test_retrieval_and_prompt_are_bounded(self):
        article = {"format_code": "1", "title": "Chip fotonico per inferenza", "plain": ""}
        corrections = [correction("Nuovo chip fotonico", f"Chip fotonico per inferenza {label}")
                       for label in "Alpha Bravo Charlie Delta Echo Foxtrot Golf Hotel India".split()]
        self.assertEqual(len(select_title_examples(article, corrections)), 4)
