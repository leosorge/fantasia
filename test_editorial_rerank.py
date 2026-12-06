from unittest import TestCase
from unittest.mock import patch, Mock

from editorial_rerank import local_rank, numbers_ok, select, regolo_rank


class RankingTest(TestCase):
    def test_numeric_claims_and_qualifiers(self):
        src = "La prova misura circa 11 ns e perdite del 3%."
        self.assertFalse(numbers_ok("La prova misura 11 ns", src))
        self.assertFalse(numbers_ok("Misurate perdite del 13%", src))
        self.assertTrue(numbers_ok("La prova misura circa 11 ns", src))
        self.assertTrue(numbers_ok("Un nuovo test di latenza", src))

    def test_regolo_only_returns_an_existing_title(self):
        from io import BytesIO
        mock = Mock()
        excerpt = "I sensori misurano l’umidità."
        candidates = ["Nuova ciclabile", "Sensori e umidità"]
        with patch("editorial_rerank.build_opener", return_value=mock):
            mock.open.return_value = BytesIO(b'{"results":[{"index":1},{"index":0}]}')
            self.assertEqual(regolo_rank(excerpt, candidates, "synthetic"), candidates[1])
            request = mock.open.call_args.args[0]
            self.assertNotIn(b"synthetic", request.data)
            self.assertEqual(request.full_url, "https://api.regolo.ai/v1/rerank")
            mock.open.return_value = BytesIO(b'{"results":[{"index":9},{"index":0}]}')
            self.assertEqual(select(excerpt, candidates, "synthetic"), candidates[1])

    def test_local_and_single(self):
        candidates = ["Un orso in montagna", "Serre: sensori misurano la temperatura"]
        excerpt = "Nelle serre i sensori misurano la temperatura."
        self.assertEqual(local_rank(excerpt, candidates), candidates[1])
        with patch("editorial_rerank.regolo_rank") as call:
            self.assertEqual(select(excerpt, candidates[:1], "synthetic"), candidates[0])
            self.assertIsNone(select(excerpt, [], "synthetic"))
            call.assert_not_called()
