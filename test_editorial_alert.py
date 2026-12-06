import io
import json
import os
from unittest import TestCase
from unittest.mock import patch, Mock

from editorial_alert import deliver, generate, main, make_alert, pick_card

CARD = {"key": "b" * 64, "title": "Prima & <titolo>", "format_code": "1",
        "source_archived": True, "output_language": "it",
        "published_news_text": "Misurato un collegamento quantistico."}


class AlertTest(TestCase):
    def test_selects_news_only_and_skips_receipts(self):
        self.assertIs(pick_card([CARD], []), CARD)
        self.assertIsNone(pick_card([CARD], [CARD["key"]]))
        self.assertIsNone(pick_card([CARD | {"source_archived": False}], []))

    def test_mail_is_multipart_and_escaped(self):
        msg = make_alert(CARD, "Misurato il link quantistico", "preview@example.invalid")
        self.assertEqual(msg["To"], "cloudscene@gmail.com")
        html = msg.get_body(("html",)).get_content()
        self.assertIn("Prima &amp; &lt;titolo&gt;", html)
        self.assertNotIn("<titolo>", html)
        for action, label in [("keep", "OK così"), ("choose", "Scegli questo"), ("custom", "Modifica così")]:
            self.assertIn("choice="+action, html)
            self.assertIn(label, html)
            self.assertIn(label, msg.get_body(("plain",)).get_content())

    def test_generation_is_local_and_never_uses_credentials(self):
        model = Mock()
        model.create_chat_completion.return_value = {"choices": [{"message": {"content": "Misurato il link quantistico"}}]}
        with patch("urllib.request.urlopen", side_effect=AssertionError), patch.dict(os.environ, {"FANTASIA_TITLE_MODEL_TOKEN": "unused"}):
            self.assertEqual(generate(CARD, model), "Misurato il link quantistico")
        prompt = model.create_chat_completion.call_args.kwargs
        self.assertIn("Misurato un collegamento", str(prompt))
        self.assertNotIn("unused", str(prompt))

    def test_empty_or_equivalent_title_never_emails(self):
        for candidate in ("", "prima & <titolo>.", "una\nseconda riga"):
            with self.assertRaises(ValueError):
                make_alert(CARD, candidate, "preview@example.invalid")

    def test_no_send_without_scheduled_opt_in(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as dest, patch("sys.argv", ["alert", "send", "-", dest]), patch.dict(os.environ, {}, clear=True), patch("editorial_alert.deliver") as sender:
            with self.assertRaises(SystemExit):
                main()
            sender.assert_not_called()


    def test_mailer_envelope_is_branded_and_idempotent(self):
        message = make_alert(CARD, "Misurato il link quantistico", "avvisi@example.org")
        with patch("editorial_alert.build_opener") as build:
            call = build.return_value.open
            call.return_value = io.BytesIO(b'{"id":"test"}')
            deliver(message, CARD["key"], "test-key-not-real")
        request = call.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "FANTASIA-editorial-alert/1.0")
        body = json.loads(request.data)
        self.assertEqual(request.full_url, "https://api.resend.com/emails")
        self.assertEqual(body["from"], "FANTASIA <avvisi@example.org>")
        self.assertEqual(body["to"], ["cloudscene@gmail.com"])
        self.assertEqual(request.get_header("Idempotency-key"), "fantasia-editorial/" + CARD["key"])
        self.assertNotIn("test-key-not-real", str(body))
