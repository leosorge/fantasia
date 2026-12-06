"""Apply requests confirmed via GitHub Actions."""
import hashlib
import json
import os
import re
from pathlib import Path
from uuid import UUID

from archive_titles import audit_and_rename, publication_dates
from drive_io import DriveManager
from expert_choice import LABELS, choose_and_adapt, parse_source, run_expert, short_pip_topic
from editorial_titles import remember, source_title
from pager import archive_card, load, rotate_batch, save, topic_groups, write
from translate_it import ItalianTranslator


def translate_payload(payload, target):
    translator = ItalianTranslator(target)
    payload["title"], payload["body"] = translator.translate(payload["title"], payload["body"])
    if payload["format_code"] == "4":
        payload["game_topic"] = payload["title"]
    if translator.tokenizer is None:
        return
    for key in ("plain", "summary", "synthesis", "scene_details"):
        payload[key] = translator.translate_text(payload[key])
    payload["blocks"] = [translator.translate_text(block) for block in payload["blocks"]]
    if game := payload.get("qwatdoku"):
        game["title"] = translator.translate_text(game["title"])
        game["points"] = [translator.translate_text(point) for point in game["points"]]
    for question in payload["questions"]:
        parts = re.split(r"(_{3,4})", question["t"])
        question["t"] = "".join(part if part.startswith("___") else translator.translate_text(part)
                                for part in parts)
        if "explanation" in question:
            question["explanation"] = translator.translate_text(question["explanation"])
        if isinstance(question["o"], list):
            question["o"] = [translator.translate_text(value) for value in question["o"]]


def update_categories(drive, root, request):
    path = root / "Qlist.txt"
    current = topic_groups(path)
    rows = request.get("groups")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise ValueError("Servono da 1 a 100 categorie")
    groups = {}
    for row in rows:
        name, terms = row["name"].strip(), row["terms"]
        if (not name or len(name) > 100 or re.search(r"[\r\n;,]", name)
                or name.casefold() == "canali seguiti" or name.casefold() in {key.casefold() for key in groups}):
            raise ValueError(f"Nome categoria non valido o duplicato: {name}")
        if not isinstance(terms, list) or not 1 <= len(terms) <= 300:
            raise ValueError(f"Inserisci almeno una parola chiave per {name}")
        terms = list(dict.fromkeys(term.strip() for term in terms))
        if any(not term or len(term) > 160 or re.search(r"[\r\n,]", term) for term in terms):
            raise ValueError(f"Parola chiave non valida in {name}")
        groups[name] = terms
    if list(current.items()) != list(groups.items()) and current != request.get("previous"):
        raise ValueError("Le categorie sono cambiate nel frattempo. Ricarica il pannello.")
    lines = []
    for number, (name, terms) in enumerate(groups.items(), 1):
        lines.append(f"{number}. {name}")
        by_length = []
        for term in terms:
            length = len(term.split())
            if not by_length or by_length[-1][0] != length:
                by_length.append((length, []))
            by_length[-1][1].append(term)
        lines.extend(f"{length} {'parola' if length == 1 else 'parole'}: {', '.join(values)}"
                     for length, values in by_length)
        lines.append("")
    drive.sync_category_specification(list(groups))
    write(path, "\n".join(lines))


QUICK_TITLE_LIMIT = 72
QUICK_TEXT_LIMIT = 450
HEADINGS = (r"TITOLO|TITOLO[- ]BREVE|SOMMARIO|TESTO|QUIZ|FRASE[- ]SINTESI|FONTE|URL|FORMATO|"
            r"CAROUSEL|GIOCO|3D|CATEGORIE|MANIFEST-CAROUSEL|QWATDOKU")


def quick_source(raw, title, summary=None, *, pip_title=False):
    """Patch the archived source without replacing details from unpublished sections."""
    clean = raw.lstrip("\ufeff").strip()
    if not re.match(r"(?i)^TITOLO[ \t]*\r?\n", clean):
        fields, body = parse_source(clean)
        source = fields.get("fonte") or fields.get("url") or ""
        categories = fields.get("categorie", "")
        sections = [("TITOLO", title), ("FONTE", source), ("CATEGORIE", categories), ("TESTO", body)]
        if pip_title:
            sections.append(("TITOLO-BREVE", title))
        if summary is not None:
            sections.append(("SOMMARIO", summary))
        return "\n\n".join(f"{key}\n{value}" for key, value in sections if value) + "\n"

    parts = re.split(rf"(?mi)^({HEADINGS})[ \t]*\r?$", clean)
    pairs = [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts), 2)]
    if not any(key.upper() == "TESTO" and value for key, value in pairs) and summary is not None:
        # Keep the original editorial body even when the file only had SOMMARIO.
        _, body = parse_source(clean)
        pairs.append(("TESTO", body))
    found_summary = False
    revised = []
    for key, value in pairs:
        section = key.upper()
        if section == "TITOLO" or (pip_title and section in {"TITOLO-BREVE", "TITOLO BREVE"}):
            value = title
        elif section == "SOMMARIO" and summary is not None:
            value = summary
            found_summary = True
        elif section == "QWATDOKU":
            value = re.sub(r"(?m)^Titolo:[^\r\n]*", lambda _: "Titolo: " + title, value, count=1)
        revised.append((key, value))
    if pip_title and not any(key.upper() in {"TITOLO-BREVE", "TITOLO BREVE"} for key, _ in revised):
        revised.append(("TITOLO-BREVE", title))
    if summary is not None and not found_summary:
        revised.append(("SOMMARIO", summary))
    return "\n\n".join(f"{key}\n{value}" for key, value in revised) + "\n"


def edit_current_card(drive, state, request, card_key):
    key = hashlib.sha256(f'admin-edit:{UUID(request["id"])}'.encode()).hexdigest()
    if key in state["processed"]:
        return
    index = next((i for i, card in enumerate(state["slots"]) if card["key"] == card_key), None)
    if index is None:
        raise ValueError("La scheda è stata aggiornata o rimossa: ricarica il pannello")
    card = state["slots"][index]
    code = card["format_code"]
    if code not in LABELS or card.get("output_language", "it") != "it" or not card.get("source_archived"):
        raise ValueError("Per questa scheda usa l’editor completo con il sorgente originale")
    requested = request.get("title")
    if requested is not None and not (
        isinstance(requested, str) and 1 <= len(requested.strip()) <= QUICK_TITLE_LIMIT
        and len(requested.splitlines()) == 1
        and not re.fullmatch(HEADINGS, requested.strip(), re.I)
    ):
        raise ValueError("Titolo non valido: usa una riga di massimo 72 caratteri")
    if code == "4" and requested is not None and not short_pip_topic(requested, requested):
        raise ValueError("Game-PIP: il titolo deve essere completo e di massimo 35 caratteri")
    summary = request.get("summary")
    if summary is not None and not (
        code == "1" and isinstance(summary, str) and 1 <= len(summary.strip()) <= QUICK_TEXT_LIMIT
        and not re.search(rf"(?mi)^({HEADINGS})[ \t]*\r?$", summary)
    ):
        raise ValueError("Testo non valido: la modifica rapida del testo è per News, fino a 450 caratteri")
    if requested is None and summary is None:
        raise ValueError("Nessuna modifica")
    archived = drive.archived_text_item(card_key)
    if not archived:
        raise ValueError("Il sorgente della scheda non si trova nell’archivio Drive")
    raw = drive.read(archived)
    fields, _ = parse_source(raw)
    if code == "3" and (fields.get("news_v1") or {}).get("manifest-carousel"):
        raise ValueError("Il Carousel ha un manifest approvato: modificalo nell’editor completo")
    before = card["title"]
    title = requested.strip() if requested is not None else before
    source_heading = title if requested is not None else source_title(raw) or before
    revised = quick_source(raw, source_heading, summary.strip() if summary is not None else None,
                           pip_title=code == "4")
    payload = choose_and_adapt(revised, "admin", forced_choice=code)
    payload["title"] = title
    if summary is not None and payload["summary"] != summary.strip():
        raise ValueError("Il filtro editoriale ha rimosso parte del testo: controlla il contenuto")
    rendered = run_expert(payload)
    drive.archive_text(key, revised)
    if before != rendered["title"]:
        remember(drive, origin="backoffice", material=card_key, format=code,
                 before=before, after=title)
    revised_item = drive.archived_text_item(key)
    if revised_item:
        remember(drive, origin="baseline", material=key, format=code,
                 after=source_heading, version=revised_item["version"])
    updated = (card | rendered | {"key": key, "source_archived": True})
    updated.pop("source_name", None)
    state["slots"][index] = updated
    state["processed"][key] = True


def apply_request(drive, root, request):
    root = Path(root)
    state = load(root / "state_12.json")
    action = request.get("action")
    if action == "rename_title_archive":
        source_names = {}
        report = audit_and_rename(drive, publication_dates(root), source_names)
        for card in state["slots"]:
            if name := source_names.get(card["key"]):
                card["source_name"] = name
        save(state, root)
        print(json.dumps(report, ensure_ascii=False))
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with Path(summary).open("a", encoding="utf-8") as stream:
                stream.write("## Analisi old_txt\n\n")
                for name, count in sorted(report.items()):
                    stream.write(f"- {name.replace('_', ' ')}: {count}\n")
        return
    if action == "refresh_layout":
        # One-time recovery of the owner's staged admin action, on the serial Pages run.
        target = "e466a181c3563630d02f80833b8ad6d0f7034a85820a170855b76e708463df84"
        if os.getenv("GITHUB_RUN_ID") == "47015062822" and any(
            card["key"] == target
            and card["title"] == "Top Noticias Scienza e Tecnologia Novembre 2026"
            for card in state["slots"]
        ):
            apply_request(drive, root, {"action": "remove", "key": target})
            print("Archiviata la scheda richiesta e rimossa dal feed.")
            return
        save(state, root)
        return
    if action == "title_revision":
        before, after = request["before"].strip(), request["after"].strip()
        if not before or not after or before == after or len(before) > 400 or len(after) > 400:
            raise ValueError("Revisione del titolo non valida")
        remember(drive, origin="chatgpt", material=str(UUID(request["id"])),
                 format=request["format"], before=before, after=after)
        return
    if action == "categories":
        update_categories(drive, root, request)
        save(state, root)
        return
    card_key = request.get("key", "")
    if not re.fullmatch(r"[0-9a-f]{64}", card_key):
        raise ValueError("Identificativo scheda non valido")
    if action == "edit":
        edit_current_card(drive, state, request, card_key)
    elif action == "remove":
        for card in state["slots"]:
            if card["key"] == card_key:
                archive_card(card, drive.archive)
                state["slots"].remove(card)
                for i, remaining in enumerate(state["slots"], 1):
                    remaining["position"] = i
                break
    elif action == "publish":
        key = hashlib.sha256(f'admin:{UUID(request["id"])}'.encode()).hexdigest()
        if key not in state["processed"]:
            if not any(card["key"] == card_key for card in state["slots"]):
                raise ValueError("La scheda originale non è più nel feed")
            body, code, language = request["text"], request["format"], request["language"]
            if language not in {"it", "en", "zh", "ja"} or code not in (LABELS.keys() | {"5", "6"}):
                raise ValueError("Lingua o formato non ammessi")
            if not isinstance(body, str) or len(body.encode()) > 45_000:
                raise ValueError("Sorgente oltre 45 KB")
            fields, _ = parse_source(body)
            if not fields.get("news_v1"):
                raise ValueError("Inserisci un sorgente Fantasia News v1")
            payload = choose_and_adapt(body, "admin", code)
            if code == "3" and payload.get("carousel_manifest"):
                manifest_language = payload["carousel_manifest"].get("language", "it")
                if language != manifest_language:
                    raise ValueError("Per cambiare lingua, usa un manifest approvato nella lingua selezionata")
            else:
                translate_payload(payload, language)
            card = run_expert(payload)
            card["html"] = card["html"].replace('<html lang="it">', f'<html lang="{language}">', 1)
            drive.archive_text(key, body)
            original = next(card for card in state["slots"] if card["key"] == card_key)
            before, after = original["title"], source_title(body)
            if (language == original.get("output_language", "it") == "it"
                    and card["format_code"] == original["format_code"] and after and before != card["title"]):
                remember(drive, origin="backoffice", material=card_key,
                         format=card["format_code"], before=before, after=after)
            archived = drive.archived_text_item(key)
            if archived and after:
                remember(drive, origin="baseline", material=key, format=card["format_code"],
                         after=after, version=archived["version"])
            entry = card | {"key": key, "source_archived": True, "output_language": language}
            if request.get("replace") is True:
                index = next(i for i, current in enumerate(state["slots"]) if current["key"] == card_key)
                state["slots"][index] = entry | {
                    field: original[field] for field in ("position", "published_on") if field in original
                }
                state["processed"][key] = True
            else:
                rotate_batch(state, [entry], drive.archive)
    else:
        raise ValueError("Azione amministrativa sconosciuta")
    save(state, root)


if __name__ == "__main__":
    drive = DriveManager()
    drive.validate()
    apply_request(drive, Path("."), json.loads(os.environ["FANTASIA_ADMIN_REQUEST"]))
