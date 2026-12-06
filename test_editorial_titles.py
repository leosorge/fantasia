import io
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from editorial_titles import propose_title, write_title_summary
from title_ab import compare


CONFIG = {"FANTASIA_TITLE_MODEL_URL": "https://example.invalid/chat/completions",
          "FANTASIA_TITLE_MODEL": "fake-model", "FANTASIA_TITLE_MODEL_TOKEN": "private-token"}
PAYLOAD = {"format_code": "1", "title": "Novità sui chip", "plain": "Il chip ottico integra 24 canali."}
CORRECTION = {"format": "1", "before": "Chip ottico: novità", "after": "Chip ottico a 16 canali",
              "origin": "backoffice"}
BASELINE = {"format": "1", "after": "Titolo di partenza", "origin": "baseline"}


def reply(value):
    return io.BytesIO(json.dumps({"choices": [{"message": {"content": value}}]}).encode())


class TitleSummaryTests(unittest.TestCase):
    def test_disabled_and_unsupported_do_not_call_model(self):
        report = Counter()
        with patch.dict(os.environ, {}, clear=True), patch("urllib.request.urlopen") as send:
            self.assertIsNone(propose_title(PAYLOAD, [CORRECTION], report))
            self.assertIsNone(propose_title(PAYLOAD | {"format_code": "4"}, [CORRECTION], report))
            send.assert_not_called()
        self.assertEqual(report, {"disabled": 1, "unsupported": 1})

    def test_reports_distinct_unchanged_invalid_and_error(self):
        report = Counter()
        with (patch.dict(os.environ, CONFIG, clear=True),
              patch("urllib.request.urlopen", side_effect=[reply("Chip ottico a 24 canali"),
                    reply(PAYLOAD["title"]), reply(None), reply("Riga uno\nRiga due"), TimeoutError()]) as send,
              patch("sys.stderr", new_callable=io.StringIO)):
            results = [propose_title(PAYLOAD, [CORRECTION, BASELINE], report) for _ in range(5)]
        self.assertEqual(results, ["Chip ottico a 24 canali", PAYLOAD["title"], None, None, None])
        self.assertEqual(report, {"requests": 5, "corrections_sent": 5, "other_sent": 0,
                                  "generated": 1, "unchanged": 1, "invalid": 2, "error": 1})
        request = send.call_args_list[0].args[0]
        prompt = json.loads(json.loads(request.data)["messages"][1]["content"])
        self.assertEqual(prompt["esempi"], [{"before": CORRECTION["before"], "after": CORRECTION["after"]}])

    def test_summary_is_append_only_and_contains_counts_not_private_text(self):
        with TemporaryDirectory() as temp:
            path = Path(temp, "summary.md")
            path.write_text("Pubblicazione\n", encoding="utf-8")
            env = CONFIG | {"GITHUB_STEP_SUMMARY": str(path)}
            with patch.dict(os.environ, env, clear=True):
                write_title_summary(Counter(generated=1, corrections_sent=2), [CORRECTION, BASELINE])
            rendered = path.read_text(encoding="utf-8")
        self.assertTrue(rendered.startswith("Pubblicazione\n"))
        self.assertIn("memoria: 1", rendered)
        self.assertIn("richieste: 2", rendered)
        for private in (*CONFIG.values(), CORRECTION["after"], BASELINE["after"]):
            self.assertNotIn(private, rendered)

    def test_ab_changes_prompt_for_three_distinct_sources(self):
        queries = [
            PAYLOAD,
            PAYLOAD | {"title": "Modulo ottico", "plain": "Il modulo ottico riduce i consumi."},
            PAYLOAD | {"title": "Nuovo prototipo", "plain": "Il chip ottico è stato provato in laboratorio."},
        ]
        correction = CORRECTION | {"origin": "test"}
        with patch("urllib.request.urlopen") as send:
            for payload in queries:
                result = compare(payload, [correction])
                self.assertEqual(result["senza_correzioni"]["esempi"], 0)
                self.assertEqual(result["con_correzioni"]["correzioni"], 1)
            send.assert_not_called()

        def mock_model(request, **_):
            prompt = json.loads(json.loads(request.data)["messages"][1]["content"])
            return reply("Chip ottico a 24 canali" if prompt["esempi"] else "Prototipo di chip")

        with patch.dict(os.environ, CONFIG, clear=True), patch("urllib.request.urlopen", side_effect=mock_model):
            result = compare(PAYLOAD, [correction], generate=True)
        self.assertEqual(result["senza_correzioni"]["titolo"], "Prototipo di chip")
        self.assertEqual(result["con_correzioni"]["titolo"], "Chip ottico a 24 canali")
