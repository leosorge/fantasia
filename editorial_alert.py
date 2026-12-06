"""Generate one unpublished editorial title suggestion and prepare its review email."""
from collections import Counter
from email.headerregistry import Address
from email.message import EmailMessage
from html import escape
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from editorial_titles import propose_title, title_identity, title_tokens
from editorial_rerank import numbers_ok, select

ADMIN = "https://leosorge.github.io/fantasia/admin/"
RECIPIENT = "cloudscene@gmail.com"


def pick_card(feed, sent):
    return next((row for row in feed if row.get("format_code") == "1"
                 and row.get("output_language") == "it" and row.get("source_archived") is True
                 and re.fullmatch(r"[a-f0-9]{64}", row.get("key", ""))
                 and row["key"] not in sent and row.get("title") and row.get("published_news_text")), None)


def make_alert(card, alternative, sender):
    current = card["title"]
    if (not 5 <= len(alternative) <= 56 or any(not c.isprintable() for c in alternative)
            or title_identity(alternative) == title_identity(current)):
        raise ValueError("Non c'è un'alternativa valida")
    choices = {"keep": "OK così", "choose": "Scegli questo", "custom": "Modifica così"}
    links = {
        action: ADMIN + "#" + urlencode({"review": card["key"], "choice": action,
                                        "current": current, "alternative": alternative})
        for action in choices
    }
    message = EmailMessage()
    message["From"] = Address(display_name="FANTASIA", addr_spec=sender)
    message["To"] = RECIPIENT
    message["Subject"] = "FANTASIA | Un titolo da rivedere"
    message.set_content(
        f"Titolo attuale: {current}\n{choices['keep']}: {links['keep']}\n\n"
        f"Alternativa del 4B: {alternative}\n{choices['choose']}: {links['choose']}\n\n"
        f"{choices['custom']}: {links['custom']}\n\n"
        "I link aprono il pannello. Nessun titolo cambia dal solo clic.\n"
    )
    def button(action):
        return (f'<a style="display:inline-block;padding:10px 16px;border-radius:6px;'
                f'background:#173655;color:#fff;text-decoration:none" href="{escape(links[action], quote=True)}">'
                f'{choices[action]}</a>')
    message.add_alternative(
        f'<html lang="it"><body><h1>Un titolo da rivedere</h1>'
        f'<p><strong>Attuale:</strong> {escape(current)}</p><p>{button("keep")}</p>'
        f'<p><strong>Alternativa del 4B:</strong> {escape(alternative)}</p><p>{button("choose")}</p>'
        f'<p>Preferisci scriverlo tu? Il pulsante apre il campo compilabile nel pannello.</p>'
        f'<p>{button("custom")}</p><p>Controlla i fatti prima di confermare. Nessun titolo cambia dal solo clic.</p>'
        '</body></html>', subtype="html",
    )
    return message


class NoResendRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def deliver(message, card_key, api_key):
    payload = {
        "from": str(message["From"]),
        "to": [RECIPIENT],
        "subject": str(message["Subject"]),
        "text": message.get_body(("plain",)).get_content(),
        "html": message.get_body(("html",)).get_content(),
    }
    request = Request("https://api.resend.com/emails", method="POST",
                      data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                      headers={"Authorization": "Bearer " + api_key,
                               "Content-Type": "application/json",
                               "User-Agent": "FANTASIA-editorial-alert/1.0",
                               "Idempotency-Key": "fantasia-editorial/" + card_key})
    with build_opener(NoResendRedirect()).open(request, timeout=20) as response:
        result = json.loads(response.read(32000))
    if not isinstance(result, dict) or not isinstance(result.get("id"), str) or not result["id"]:
        raise ValueError("Il mailer non ha confermato la consegna al proprio servizio")


def generate(card, model, rerank_key=""):
    excerpt = card["published_news_text"]
    candidates = []
    published_terms = set(title_tokens(excerpt))
    angles = (
        "Indica subito chi ha fatto cosa.",
        "Metti a fuoco il fatto tecnico centrale, senza aggiungere una conseguenza.",
        "Riformula con parole diverse mantenendo i fatti e i qualificatori della fonte.",
    )
    for index, angle in enumerate(angles):
        def local_complete(data):
            messages = [dict(message) for message in data["messages"]]
            messages[0]["content"] += " " + angle
            result = model.create_chat_completion(messages=messages, max_tokens=80,
                                                  temperature=0.25, seed=7 + index)
            return result["choices"][0]["message"]["content"]
        report = Counter()
        candidate = propose_title({"title": card["title"], "format_code": "1", "plain": excerpt},
                                  [], report, complete_in_process=local_complete)
        if (report["generated"] and candidate and all(c.isprintable() for c in candidate)
                and "…" not in candidate and "..." not in candidate and numbers_ok(candidate, excerpt)
                and published_terms.intersection(title_tokens(candidate))
                and all(title_identity(candidate) != title_identity(other) for other in candidates)):
            candidates.append(candidate)
    return select(excerpt, candidates, rerank_key)


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in {"preview", "send"}:
        raise SystemExit("Uso: editorial_alert.py preview|send feed.json cartella_output")
    mode, feed_source, dest = sys.argv[1:]
    out = Path(dest)
    out.mkdir(parents=True, exist_ok=True)
    receipts_file = out / "sent.json"
    receipts = json.loads(receipts_file.read_text()) if receipts_file.exists() else []
    if mode == "send":
        event = os.getenv("GITHUB_EVENT_NAME")
        allowed = event in {"schedule", "workflow_dispatch"} or (
            event == "push" and os.getenv("FANTASIA_FIRST_SEND") == "true"
        )
        if (not allowed or os.getenv("GITHUB_REF") != "refs/heads/main"
                or os.getenv("SEND_MODE") != "send" or os.getenv("FANTASIA_EDITORIAL_ALERTS") == "false"):
            raise SystemExit("Invio non autorizzato in questa esecuzione")
        sender = os.environ.get("FANTASIA_ALERT_SENDER") or "onboarding@resend.dev"
        api_key = os.environ.get("FANTASIA_ALERT_RESEND_API_KEY")
        if not sender or not api_key or not re.fullmatch(r"[a-zA-Z0-9._+%-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}", sender):
            raise SystemExit("Configurare il mittente verificato e la chiave Resend")
        with urlopen(ADMIN, timeout=15) as response:
            if b"./editorial-review.mjs" not in response.read(500_000):
                raise SystemExit("Il pannello di revisione non è ancora online. Nessuna mail inviata.")
        with urlopen(ADMIN + "feed.json", timeout=15) as response:
            feed = json.loads(response.read(2_000_000))
    else:
        sender = "fantasia-preview@example.invalid"
        feed = json.loads(Path(feed_source).read_text(encoding="utf-8"))
    card = pick_card(feed, receipts)
    if not card:
        print("Nessuna nuova notizia italiana da rivedere.")
        return
    from llama_cpp import Llama
    model = Llama(model_path=os.environ["FANTASIA_QWEN_PATH"], n_ctx=3072,
                  n_threads=min(4, os.cpu_count() or 1), n_batch=256, verbose=False)
    regolo_key = os.getenv("FANTASIA_ALERT_REGOLO_TOKEN", "").strip() if mode == "send" else ""
    alternative = generate(card, model, regolo_key)
    if not alternative:
        if mode == "send":
            receipts_file.write_text(json.dumps((receipts + [card["key"]])[-250:]))
        print("Il 4B non ha proposto un titolo valido e diverso; nessuna mail.")
        return
    message = make_alert(card, alternative, sender)
    if mode == "preview":
        (out / "anteprima-fantasia.eml").write_bytes(message.as_bytes())
        return
    try:
        deliver(message, card["key"], api_key)
    except HTTPError as exc:
        status = exc.code
        try:
            if exc.headers.get_content_type() == "application/json":
                payload = json.loads(exc.read(8192))
                detail = str(payload.get("message", "")).casefold()
                error_name = payload.get("name", "")
            else:
                detail = ""
                error_name = ""
        except (OSError, ValueError, AttributeError):
            detail = ""
            error_name = ""
        finally:
            exc.close()
        if "testing emails" in detail:
            reason = " Il mittente di prova può scrivere solo alla casella dell’account Resend."
        elif "not verified" in detail:
            reason = " Il dominio del mittente non è verificato."
        elif error_name in ("invalid_api_key", "restricted_api_key"):
            reason = " Resend non accetta la chiave per questo invio."
        elif status == 409:
            reason = " Richiesta già registrata o in corso: non ritentare senza controllare il log."
        else:
            reason = ""
        raise SystemExit(f"Resend non ha accettato l’invio (HTTP {status})." + reason) from None
    except (OSError, ValueError):
        raise SystemExit("Invio non confermato da Resend. Controllare il mittente e il registro prima di riprovare.") from None
    receipts_file.write_text(json.dumps((receipts + [card["key"]])[-250:]))
    print("Resend ha accettato un avviso editoriale.")


if __name__ == "__main__":
    main()
