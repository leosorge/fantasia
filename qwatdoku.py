"""Sezioni editoriali e generazione della scheda Qwatdoku."""
import json
import re
from html import escape
from pathlib import Path


def parse_qwatdoku(section):
    fields = dict(re.findall(r"(?m)^(Titolo|[1-8]|Decisivo|Verdetto):[ \t]*(.+)$", section))
    points = [fields.get(str(i), "").strip() for i in range(1, 9)]
    verdict = fields.get("Verdetto", "").strip()
    if (not fields.get("Titolo", "").strip() or not all(points)
            or len({point.casefold() for point in points}) != 8
            or fields.get("Decisivo", "").strip() not in tuple("12345678") + ("-",)
            or verdict not in {"Regge", "Non regge", "Da verificare"}):
        raise ValueError("QWATDOKU: servono Titolo, otto svolte distinte, Decisivo (1–8) e Verdetto")
    return {"title": fields["Titolo"].strip(), "points": points,
            "decisive": int(fields["Decisivo"]) if fields["Decisivo"].strip() != "-" else None, "verdict": verdict}


def section_text(data):
    points = "\n".join(f"{i}: {point}" for i, point in enumerate(data["points"], 1))
    return f'QWATDOKU\nTitolo: {data["title"]}\n{points}\nDecisivo: {data["decisive"] or chr(45)}\nVerdetto: {data["verdict"]}'


def extract_qwatdoku(title, text):
    """Genera una bozza estrattiva solo se il testo contiene otto passaggi distinti."""
    points = []
    for line in re.split(r"\n+|(?<=[.!?])\s+(?=[A-ZÀ-Ü])", text):
        line = " ".join(line.split())
        if (24 <= len(line) <= 165 and not re.search(r"https?://|ha pubblicato questo video|^\d+:\d+", line)
                and line.casefold() not in {point.casefold() for point in points}):
            points.append(line)
    if len(points) < 8:
        return None
    # Conserva l'ordine del testo e include l'ultimo passaggio disponibile.
    selected = [points[i * (len(points) - 1) // 7] for i in range(8)]
    return {"title": title, "points": selected, "decisive": None, "verdict": "Da verificare"}


def render_qwatdoku(data, source_url=""):
    template = (Path(__file__).parent / "assets" / "qwatdoku.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    title = escape(data["title"])
    heading, footer = title, ""
    if source_url.startswith(("https://", "http://")):
        link = f'<a href="{escape(source_url)}" target="_blank" rel="noopener">'
        heading = f'{link}{title}</a>'
        footer = f'<footer>{link}Materiale originale</a></footer>'
    fields = {"TITLE": title, "HEADING": heading, "DATA": payload, "SOURCE": footer}
    return re.sub(r"__QWAT_(TITLE|HEADING|DATA|SOURCE)__", lambda m: fields[m[1]], template)
