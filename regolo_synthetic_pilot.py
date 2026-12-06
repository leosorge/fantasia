"""Run a fixed, synthetic-only title comparison against Regolo."""
from collections import Counter
import contextlib
from io import StringIO
import json
import os
from pathlib import Path
import sys
import urllib.request

import title_ab

ENDPOINT = "https://api.regolo.ai/v1/chat/completions"
MODEL = "apertus-70b"
FIXTURE = Path("fixtures/regolo_synthetic_ab.json")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ConstrainPilot(urllib.request.BaseHandler):
    def https_request(self, request):
        if request.full_url != ENDPOINT or request.get_method() != "POST":
            raise ValueError("Richiesta al di fuori del perimetro del pilota")
        content = json.loads(request.data)
        if content.get("model") != MODEL:
            raise ValueError("Modello diverso da quello del pilota")
        content["max_tokens"] = 96
        request.data = json.dumps(content, ensure_ascii=False).encode("utf-8")
        return request


def main():
    key = os.environ.get("FANTASIA_REGOLO_TEST_TOKEN", "").strip()
    os.environ["FANTASIA_TITLE_MODEL_URL"] = ENDPOINT
    os.environ["FANTASIA_TITLE_MODEL"] = MODEL
    os.environ.pop("FANTASIA_TITLE_MODEL_TOKEN", None)
    if key:
        os.environ["FANTASIA_TITLE_MODEL_TOKEN"] = key
    urllib.request.install_opener(urllib.request.build_opener(NoRedirect(), ConstrainPilot()))
    # Exclude all application seeds. Only the fixed synthetic fixtures may be sent.
    title_ab.SEEDS = ()
    sys.argv = ["title_ab.py", str(FIXTURE), *(["--generate"] if key else [])]
    out = StringIO()
    with contextlib.redirect_stdout(out):
        title_ab.cli()
    report = json.loads(out.getvalue())
    rows = report["casi"]
    arms = [row[name] for row in rows for name in ("senza_correzioni", "con_correzioni")]
    if not key:
        message = "Chiave test assente: eseguito solo il recupero locale, nessuna richiesta a Regolo."
        print(message)
        print(f"Casi sintetici: {len(rows)}.")
        status = 0
    else:
        results = Counter(item["esito"] for item in arms)
        if "error" in results or "disabled" in results:
            message = "Regolo non ha risposto correttamente a tutte le richieste."
            status = 1
        else:
            message = "Confronto Regolo eseguito solo con dati sintetici."
            status = 0
        print(message)
        print("Esiti:", json.dumps(results, ensure_ascii=False, sort_keys=True))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write("## Pilota Regolo / FANTASIA\n\n" + message + "\n")
            file.write(f"\n- Casi: {len(rows)}\n- Variante B con esempi: {sum(bool(r['con_correzioni']['esempi']) for r in rows)}\n")
            if key:
                file.write("\n" + "\n".join(f"- {label}: {count}" for label, count in sorted(results.items())) + "\n")
                # The input and outputs are synthetic. HTML escaping prevents Markdown in model output.
                import html
                file.write("\n<table><tr><th>Caso</th><th>Senza correzioni</th><th>Con correzioni</th></tr>\n")
                for i, row in enumerate(rows, 1):
                    a, b = [html.escape(row[arm]["titolo"]).replace("\u0000", "") for arm in ("senza_correzioni", "con_correzioni")]
                    # Suppress a token echoed by a misbehaving service before rendering the summary.
                    safe_key = html.escape(key)
                    file.write(f"<tr><td>{i}</td><td>{a.replace(safe_key, '[chiave omessa]')}</td><td>{b.replace(safe_key, '[chiave omessa]')}</td></tr>\n")
                file.write("</table>\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
