"""Verify Regolo Qwen3-Reranker-4B on a fixed synthetic example."""
import json
import os
import urllib.error
import urllib.request

ENDPOINT = "https://api.regolo.ai/v1/rerank"
MODEL = "Qwen3-Reranker-4B"
PAYLOAD = {
    "model": MODEL,
    "query": (
        "<Instruct>: Given an editorial topic, rank the candidate headlines by topical relevance."
        "\n<Query>: Un processore fotonico trasmette dati fra chip con segnali ottici."
    ),
    "documents": [
        "<Document>: Tre orti urbani raccolgono la pioggia in cisterne.",
        "<Document>: Una pista ciclabile cambia il traffico in centro.",
        "<Document>: Chip fotonici trasferiscono dati usando la luce.",
    ],
    "top_n": 3,
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    key = os.environ.get("FANTASIA_REGOLO_TEST_TOKEN", "").strip()
    if not key:
        print("Regolo 4B: chiave di test assente, nessuna richiesta.")
        return 0
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(PAYLOAD, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            payload = json.loads(response.read(65536))
        # The API returns rankings, not titles.
        rank = [item["index"] for item in payload["results"]]
        if not rank or any(type(index) is not int or index not in range(3) for index in rank):
            raise ValueError("Answer does not contain valid candidate indexes")
    except urllib.error.HTTPError as error:
        content_type = error.headers.get_content_type()
        category = content_type if content_type in {"application/json", "text/html"} else "altro"
        print(f"Regolo 4B: HTTP {error.code} ({category}).")
        error.close()
        return 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Regolo 4B: risposta o collegamento non valido ({type(error).__name__}).")
        return 1
    if rank[0] != 2:
        print("Regolo 4B: API raggiunta, ma il caso fittizio non è ordinato come atteso.")
        return 1
    print("Regolo 4B: caso sintetico superato, il titolo pertinente è al primo posto.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
