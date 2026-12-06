"""Generate one unpublished editorial title suggestion and prepare its review email."""
from collections import Counter
from email.message import EmailMessage
from html import escape
import json
import os
from pathlib import Path
import re
import smtplib
import ssl
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

from editorial_titles import propose_title, title_identity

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
    message["From"] = sender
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


def generate(card, model):
    # Reuse the production prompt/validation. In-process callback cannot send editorial data over the network.
    def local_complete(data):
        result = model.create_chat_completion(messages=data["messages"], max_tokens=80,
                                              temperature=0.0, seed=7)
        return result["choices"][0]["message"]["content"]
    report = Counter()
    candidate = propose_title({"title": card["title"], "format_code": "1",
                               "plain": card["published_news_text"]}, [], report,
                              complete_in_process=local_complete)
    return candidate if report["generated"] else None


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in {"preview", "send"}:
        raise SystemExit("Uso: editorial_alert.py preview|send feed.json cartella_output")
    mode, feed_source, dest = sys.argv[1:]
    out = Path(dest)
    out.mkdir(parents=True, exist_ok=True)
    receipts_file = out / "sent.json"
    receipts = json.loads(receipts_file.read_text()) if receipts_file.exists() else []
    if mode == "send":
        if (os.getenv("GITHUB_EVENT_NAME") != "schedule" or os.getenv("GITHUB_REF") != "refs/heads/main"
                or os.getenv("FANTASIA_EDITORIAL_ALERTS") != "true"):
            raise SystemExit("Invio non autorizzato in questa esecuzione")
        sender, password = os.environ.get("FANTASIA_ALERT_SENDER"), os.environ.get("FANTASIA_ALERT_GMAIL_APP_PASSWORD")
        if not sender or not password or not re.fullmatch(r"[^\s@<>]+@gmail\.com", sender):
            raise SystemExit("Configurare il mittente Gmail e il secret dedicato")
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
    alternative = generate(card, model)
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
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as smtp:
            smtp.login(sender, password)
            smtp.send_message(message, from_addr=sender, to_addrs=[RECIPIENT])
    except (smtplib.SMTPException, OSError):
        raise SystemExit("Invio non confermato da Gmail. Controllare il mittente e il registro prima di riprovare.") from None
    receipts_file.write_text(json.dumps((receipts + [card["key"]])[-250:]))
    print("Gmail ha accettato un avviso editoriale.")


if __name__ == "__main__":
    main()
