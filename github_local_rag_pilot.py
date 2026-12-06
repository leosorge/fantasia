"""Evaluate the production title path on a fixed synthetic suite using local CPU inference."""
from collections import Counter
import html
import io
import json
import os
from pathlib import Path
import re
import time
from unittest.mock import patch

from llama_cpp import Llama

from expert_choice import choose_and_adapt
import title_ab

FIXTURE = Path(__file__).with_name("fixtures") / "github_runner_synthetic_ab.json"
URL = "http://127.0.0.1:18765/v1/chat/completions"
ARMS = ("senza_correzioni", "con_correzioni")


def review_flags(result, case):
    if result["esito"] != "generated":
        return []
    candidate = result["titolo"]
    flags = []
    for pattern in case.get("flag_patterns", []):
        if re.search(pattern, candidate, re.I):
            flags.append("affermazione_da_verificare")
            break
    for claim in case.get("qualified_values", []):
        value = re.escape(claim)
        if re.search(rf"(?<!\d){value}(?!\d)", candidate) and not re.search(
            r"\b(?:circa|all['’]incirca|intorno|quasi|stim\w*)\b|[~≈]", candidate, re.I
        ):
            flags.append("qualificatore_mancante")
            break
    return flags


def main():
    name = os.environ["PILOT_MODEL"]
    model_file = os.environ["PILOT_MODEL_PATH"]
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    model = Llama(model_path=model_file, n_ctx=3072, n_threads=min(4, os.cpu_count() or 1),
                  n_batch=256, verbose=False)
    calls = 0

    def local_call(request, **_):
        nonlocal calls
        if request.full_url != URL or request.get_method() != "POST" or request.has_header("Authorization"):
            raise ValueError("Il pilota accetta solo inferenza in memoria, senza credenziali")
        data = json.loads(request.data)
        if data.get("model") != name:
            raise ValueError("Modello di prova non valido")
        calls += 1
        output = model.create_chat_completion(messages=data["messages"], max_tokens=80,
                                              temperature=0.0, seed=7)
        return io.BytesIO(json.dumps(output, ensure_ascii=False).encode("utf-8"))

    title_ab.SEEDS = ()
    counts = {arm: Counter() for arm in ARMS}
    flags = {arm: 0 for arm in ARMS}
    corrections = [row | {"origin": "test"} for row in fixture["corrections"]]
    results = []
    started = time.monotonic()
    with patch.dict(os.environ, {"FANTASIA_TITLE_MODEL_URL": URL, "FANTASIA_TITLE_MODEL": name,
                                 "FANTASIA_TITLE_MODEL_TOKEN": ""}), patch("urllib.request.urlopen", local_call):
        for case in fixture["cases"]:
            payload = choose_and_adapt(case["source"], "prova sintetica", forced_choice=case["format"])
            result = title_ab.compare(payload, corrections, generate=True)
            result["caso"] = case["id"]
            for arm in ARMS:
                row = result[arm]
                counts[arm][row["esito"]] += 1
                row["segnali_editoriali"] = review_flags(row, case)
                flags[arm] += bool(row["segnali_editoriali"])
            results.append(result)
            print("FANTASIA_CASE", json.dumps(result, ensure_ascii=False), flush=True)
    stats = {"modello": name, "casi": len(results), "richieste_locali": calls,
             "secondi": round(time.monotonic() - started, 1),
             "esiti": counts, "segnali_editoriali": flags}
    print("FANTASIA_RESULT", json.dumps(stats, ensure_ascii=False), flush=True)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(f"## Pilota locale · {html.escape(name)}\n\n")
            file.write(f"{len(results)} casi sintetici, {calls} inferenze locali. Nessun deploy.\n\n")
            file.write("<table><tr><th>Caso</th><th>Senza correzioni</th><th>Con correzioni</th></tr>")
            for result in results:
                cols = [html.escape(result["caso"])]
                cols.extend(html.escape(result[arm]["titolo"] + " · " + result[arm]["esito"])
                            for arm in ARMS)
                file.write("<tr>" + "".join(f"<td>{value}</td>" for value in cols) + "</tr>")
            file.write("</table>\n\nI segnali automatici sono parziali: non certificano la correttezza editoriale.\n")
    return int(any(count["error"] or count["disabled"] for count in counts.values()))


if __name__ == "__main__":
    raise SystemExit(main())
