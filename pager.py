"""Stato persistente e feed a rotazione di ventiquattro schede."""
import base64
import hashlib
import json
import re
import unicodedata
from datetime import date, datetime
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from expert_choice import fit_comics_layout, refresh_kippu_card, refresh_prism_excerpt, safe_url, update_legacy_3d

LIMIT = 24


def receipt(item, body=None):
    version = item.get("version", "") if body is None else hashlib.sha256(body.encode()).hexdigest()
    return hashlib.sha256(f'{item["id"]}:{version}'.encode()).hexdigest()


def now_in_rome():
    try:
        zone = ZoneInfo("Europe/Rome")
    except ZoneInfoNotFoundError:
        zone = None
    return datetime.now(zone)


def today():
    return now_in_rome().date().isoformat()


def load(path):
    path = Path(path)
    if not path.exists():
        return {"slots": [], "processed": {}}
    state = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or set(state) - {"slots", "processed", "seeded"}
            or not {"slots", "processed"} <= set(state) or len(state["slots"]) > LIMIT):
        raise ValueError("Stato pager incompatibile.")
    return state


class DemoFrames(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cards = []
        self.read_label = False
        self.label = ""

    def handle_starttag(self, tag, attrs):
        if tag == "h2":
            self.read_label = True
            self.label = ""
        if tag != "iframe":
            return
        fields = dict(attrs)
        if not fields.get("srcdoc") or not fields.get("title"):
            return
        label = fields.get("data-format") or re.sub(r"^\d+\.\s*", "", self.label.strip())
        if not label:
            return
        key = hashlib.sha256(f'demo:{len(self.cards)}:{fields["title"]}'.encode()).hexdigest()
        self.cards.append({"key": key, "title": fields["title"], "html": fields["srcdoc"],
                           "format_label": label, "format_code": "5.0" if fields.get("data-fit") == "3d" else "demo"})

    def handle_endtag(self, tag):
        if tag == "h2":
            self.read_label = False

    def handle_data(self, data):
        if self.read_label:
            self.label += data


def archive_card(card, archive):
    words = re.findall(r"[^\W_]+(?:[.’'\-][^\W_]+)*", card["title"], flags=re.UNICODE)[:3]
    stem = "_".join(words)[:90] or "Scheda"
    published_on = date.fromisoformat(card.get("published_on") or today())
    archive(card["key"], f"{stem}_{published_on:%d%m%y}.html", card["html"])


def initialize_feed(state, demo_path, archive):
    if state.get("seeded") or not demo_path.is_file():
        return
    source = demo_path.read_text(encoding="utf-8-sig")
    if "FANTASIA — Demo</title>" not in source:
        return
    parser = DemoFrames()
    parser.feed(source)
    if not 1 <= len(parser.cards) <= LIMIT:
        raise ValueError(f"La pagina demo di partenza deve contenere da 1 a {LIMIT} schede.")
    combined = state["slots"] + parser.cards
    for card in reversed(combined[LIMIT:]):
        archive_card(card, archive)
    state["slots"] = [dict(card, position=i) for i, card in enumerate(combined[:LIMIT], 1)]
    state["seeded"] = True


def rotate_batch(state, entries, archive):
    if not entries:
        return
    combined = list(reversed(entries)) + state["slots"]
    for card in reversed(combined[LIMIT:]):
        archive_card(card, archive)
    state["slots"] = [dict(card, position=i) for i, card in enumerate(combined[:LIMIT], 1)]
    state["processed"].update(dict.fromkeys((entry["key"] for entry in entries), True))


def searchable(value):
    folded = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in folded if not unicodedata.combining(c))))


def topic_groups(path=None):
    path = path or Path(__file__).resolve().with_name("Qlist.txt")
    groups = {}
    name = None
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if match := re.match(r"^\d+\.\s+(.+)$", line):
                name = match[1]
                groups[name] = []
            elif name and re.match(r"^\d+\s+parol[ae]\s*:", line, re.I):
                groups[name].extend(word.strip() for word in line.split(":", 1)[1].split(",") if word.strip())
    return groups


TOPIC_CONTEXT = json.loads(Path(__file__).with_name("topic-context.json").read_text(encoding="utf-8"))
CONTEXTUAL_TERMS = frozenset(searchable(term) for term in TOPIC_CONTEXT["terms"])
QUANTUM_ANCHORS = frozenset(searchable(term) for term in TOPIC_CONTEXT["anchors"])


def card_categories(item, groups):
    if categories := item.get("categories"):
        return categories
    words = searchable(item["title"])
    title = f" {words} "
    has_quantum = bool(QUANTUM_ANCHORS.intersection(words.split()))

    def matches(term):
        term = searchable(term)
        return bool(term and f" {term} " in title and (term not in CONTEXTUAL_TERMS or has_quantum))

    return [name for name, terms in groups.items() if any(matches(term) for term in terms)]


FILTER_SCRIPT = r"""<script>
const query = document.querySelector("#feed-search");
const category = document.querySelector("#feed-category");
const status = document.querySelector("#search-status");
const cards = [...document.querySelectorAll(".feed-card")];
const categoryDots = [...document.querySelectorAll(".category-dot")];
function closeCategoryDots(except) {
  for (const dot of categoryDots) if (dot !== except) dot.removeAttribute("data-open");
}
for (const dot of categoryDots) {
  dot.addEventListener("click", event => {
    if (event.pointerType !== "touch" && !matchMedia("(hover:none)").matches) return;
    const wasOpen = dot.hasAttribute("data-open");
    closeCategoryDots();
    if (!wasOpen) dot.setAttribute("data-open", "");
  });
}
document.addEventListener("pointerdown", event => closeCategoryDots(event.target.closest(".category-dot")));
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && event.target instanceof Element) {
    closeCategoryDots();
    if (event.target.matches(".category-dot:focus-visible")) event.target.blur();
  }
});
const tokens = text => text.normalize("NFKD").toLowerCase().replace(/\p{M}/gu,"").match(/[\p{L}\p{N}]+/gu) ?? [];
function filter() {
  const terms = tokens(query.value);
  let count = 0;
  for (const card of cards) {
    const matches = (!category.value || JSON.parse(card.dataset.categories).includes(category.value))
      && terms.every(term => tokens(card.dataset.search).some(word => word.startsWith(term)));
    card.hidden = !matches;
    if (matches) count++;
  }
  status.textContent = count ? count + " di " + cards.length + " schede" : "Nessuna scheda corrispondente";
}
document.querySelectorAll(".qwat-toggle").forEach(button => {
  const section = button.closest(".feed-card");
  const original = section.querySelector("iframe");
  let game;
  button.addEventListener("click", () => {
    const active = button.getAttribute("aria-pressed") === "true";
    if (!game) game = section.querySelector("template").content.firstElementChild.cloneNode(true);
    if (active) game.replaceWith(original);
    else original.replaceWith(game);
    button.setAttribute("aria-pressed", String(!active));
  });
});
query.addEventListener("input", filter);
category.addEventListener("change", filter);
</script>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;padding:12px;color:#eff7fb;background:#101820;font:16px "DM Sans",system-ui,sans-serif}
header,main{max-width:1464px;margin:auto}header{margin-bottom:12px}
h1,h2{margin:0}h1{font-size:22px}h2{font-size:14px;margin-bottom:6px}
.masthead{display:block;width:100%;height:auto;border-radius:10px;margin-top:8px;background:#f8f8f8}
main{display:grid;grid-template-columns:repeat(3,minmax(0,480px));gap:18px 12px}
iframe{display:block;width:100%;aspect-ratio:4/5;border:0;border-radius:10px;background:#162a3a}
.feed-filters{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;margin:12px 0}
.feed-updated{margin-inline-start:auto;white-space:nowrap;font-size:.875em}
.feed-filters input,.feed-filters select{font:inherit;color:inherit;background:#162a3a;border:1px solid #597787;border-radius:6px;padding:6px;max-width:100%}
.qwat-toggle{margin-top:5px;font:600 14px/1.25 "DM Sans",system-ui,sans-serif;color:#eff7fb;background:#133343;border:1px solid #688496;border-radius:6px;padding:6px 9px;cursor:pointer}
.qwat-accent{font:400 18px/1 Bangers,Impact,fantasy;letter-spacing:.025em}
.qwat-toggle[aria-pressed="false"] .qwat-return,.qwat-toggle[aria-pressed="true"] .qwat-start{display:none}
.qwat-toggle:focus-visible{outline:2px solid #8ef3d5;outline-offset:2px}
.feed-card{position:relative}
.category-marker{position:absolute;z-index:3;top:7px;right:7px}
.category-dot{display:grid;place-items:center;width:30px;height:30px;padding:0;
 border:1px solid #fff;border-radius:50%;background:#14283b;color:#fff;cursor:pointer;
 box-shadow:0 0 0 1px #102231,0 2px 6px #0008}
.category-dot-mark{display:block;width:12px;height:12px;background:#d9f9ff;border-radius:50%}
.category-dot:hover,.category-dot:focus-visible{background:#244661}
.category-dot:focus-visible{outline:2px solid #8ce2f7;outline-offset:2px}
.category-tip{display:none;position:absolute;top:100%;right:0;width:max-content;max-width:min(280px,calc(100vw - 40px));
 padding:7px 9px;margin:2px 0 0;background:#192e41;color:#fff;border:1px solid #688496;border-radius:6px;font-size:13px;
 overflow-wrap:anywhere;pointer-events:none}
@media(hover:hover){.category-dot:hover + .category-tip{display:block}}
.category-dot:focus-visible + .category-tip,.category-dot[data-open] + .category-tip{display:block}
@media(max-width:1050px){main{grid-template-columns:repeat(2,minmax(0,480px))}}
.mobile-card{display:none}
@media(max-width:660px){
  main{grid-template-columns:minmax(0,1fr);gap:8px}
  .feed-card > :is(iframe,.category-marker,.qwat-toggle){display:none}
  .mobile-card{display:block;padding:11px 12px;border:2px solid var(--card-border,#93a9bc);border-radius:8px;
    color:inherit;font:600 16px/1.35 "DM Sans",system-ui,sans-serif;overflow-wrap:anywhere}
  .mobile-card:focus-visible{outline:2px solid white;outline-offset:2px}
}
"""


from qwatdoku import render_qwatdoku


def apply_curated_titles(slots):
    """One-time headline edits on existing cards; preserve content and positions."""
    path = Path(__file__).with_name("editorial-title-fixes.json")
    fixes = json.loads(path.read_text(encoding="utf-8"))
    for card in slots:
        edit = fixes.get(card["key"])
        if not edit or card["title"] != edit["before"]:
            continue
        old, new = card["title"], edit["after"]
        card["title"] = new
        if (puzzle := card.get("qwatdoku")) and puzzle.get("verdict") == "Da verificare":
            previous = puzzle.get("title", "")
            if previous == old or (old.endswith("…") and previous.startswith(old[:-1])):
                puzzle["title"] = new
        html = card["html"]
        html = re.sub(r"(>\s*)" + re.escape(escape(old)) + r"(\s*<)",
                      lambda m: m[1] + escape(new) + m[2], html)
        for ascii_only in (True, False):
            quoted_old = json.dumps(old, ensure_ascii=ascii_only).replace("<", "\\u003c")
            quoted_new = json.dumps(new, ensure_ascii=ascii_only).replace("<", "\\u003c")
            html = html.replace(quoted_old, quoted_new)
        card["html"] = html


FEED_FONT = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&amp;display=swap">'
CARD_TYPOGRAPHY = """<style id="fantasia-typography">
html body, body :is(h1,h2,h3,h4,p,blockquote,figcaption,summary,li,a,button,input,select,textarea,time,label),
body :is(.title,.subtitle,.question,.eyebrow,.tile span,#cb .serif) {
    font-family: "DM Sans", system-ui, sans-serif !important;
}
</style>"""


def with_feed_typography(card_html):
    head = re.search(r"</head\s*>", card_html, re.IGNORECASE)
    doctype = re.match(r"<!doctype[^>]*>", card_html, re.IGNORECASE)
    offset = head.start() if head else doctype.end() if doctype else 0
    return card_html[:offset] + FEED_FONT + CARD_TYPOGRAPHY + card_html[offset:]


FORMAT_BORDER = {
    "1": "#60a5fa", "2": "#facc15", "3": "#2dd4bf", "4": "#fb923c",
    "5": "#a78bfa", "6.1": "#f87171", "6.2": "#22d3ee", "6.3": "#f472b6",
    "7": "#a3e635",
}


def render_page(slots, heading="FANTASIA", groups=None):
    cards = []
    groups = topic_groups() if groups is None else groups
    available = dict.fromkeys([*groups, "Canali seguiti"])
    for item in slots:
        is_animation = item.get("format_code", "").startswith("5.")
        format_label = "3D" if is_animation else item["format_label"]
        categories = card_categories(item, groups) or ["Senza categoria"]
        available.update(dict.fromkeys(categories))
        tooltip = " / ".join([format_label, *categories])
        search_text = item["title"]
        game_button = ""
        card_html = item["html"]
        source = re.search(r'<a\s+href="([^"]+)"[^>]*>Materiale originale</a>', card_html)
        if item.get("qwatdoku"):
            game = render_qwatdoku(item["qwatdoku"], unescape(source[1]) if source else "")
            if item["format_code"] == "7":
                card_html = game
            else:
                game = with_feed_typography(game)
                game_button = ('<button type="button" class="qwat-toggle" aria-pressed="false">'
                               '<span class="qwat-start">Gioca a <span class="qwat-accent">Qwatdoku</span></span>'
                               '<span class="qwat-return">Torna alla scheda</span></button>'
                               f'<template><iframe title="Qwatdoku" sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox" '
                               f'srcdoc="{escape(game, quote=True)}"></iframe></template>')
        if item["format_code"] == "6.1" or item["format_label"] == "American Comics":
            card_html = fit_comics_layout(card_html)
        card_html = with_feed_typography(card_html)
        link = safe_url(unescape(source[1])) if source else ""
        short_title = escape(item.get("short_title") or item["title"])
        border = FORMAT_BORDER.get("5" if is_animation else item["format_code"], "#93a9bc")
        mobile_card = (f'<a class="mobile-card" style="--card-border:{border}" '
                       f'href="{escape(link)}">{short_title}</a>' if link else
                       f'<span class="mobile-card" style="--card-border:{border}">{short_title}</span>')
        cards.append(f'<section class="feed-card" tabindex="0" '
                     f'data-categories="{escape(json.dumps(categories, ensure_ascii=False), quote=True)}" '
                     f'data-search="{escape(search_text, quote=True)}">'
                     f'<div class="category-marker"><button class="category-dot" type="button" '
                     f'aria-label="Tipo e categoria della scheda" aria-describedby="category-{item["position"]}">'
                     '<span class="category-dot-mark" aria-hidden="true"></span></button>'
                     f'<p class="category-tip" role="tooltip" id="category-{item["position"]}">{escape(tooltip)}</p></div>'
                     f'<iframe title="{escape(item["title"])}" data-format="{escape(format_label)}" '
                     'loading="lazy" sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox" '
                     f'srcdoc="{escape(card_html, quote=True)}"></iframe>{game_button}{mobile_card}</section>')
    options = "".join(f'<option value="{escape(name, quote=True)}">{escape(name)}</option>' for name in available)
    updated_at = now_in_rome()
    filters = ('<div class="feed-filters"><label>Cerca <input id="feed-search" type="search" '
               'placeholder="Solo titolo"></label><label>Categoria <select id="feed-category">'
               f'<option value="">Tutte</option>{options}</select></label>'
               f'<span id="search-status" role="status">{len(cards)} schede</span>'
               f'<time class="feed-updated" datetime="{updated_at.isoformat(timespec="minutes")}">'
               f'Ultimo aggiornamento {updated_at:%d/%m/%Y · %H:%M}</time></div>')
    body = "".join(cards) or "<p>Nessun contenuto nel feed.</p>"
    banner = Path(__file__).resolve().parent / "assets" / "qwat-masthead.jpg"
    masthead = ""
    if banner.is_file():
        data = base64.b64encode(banner.read_bytes()).decode("ascii")
        masthead = (f'<img class="masthead" src="data:image/jpeg;base64,{data}" '
                    'alt="L’esploratore del Qwat, vignetta cromata nel laboratorio Q-13">')
    return (f'<!doctype html><html lang="it"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<link rel="icon" type="image/png" href="data:image/png;base64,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">'
            f'<title>{escape(heading)}</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bangers&amp;display=swap">{FEED_FONT}<style>{STYLE}</style></head>'
            f'<body><header><h1>{escape(heading)}</h1>{masthead}{filters}</header><main>{body}</main>{FILTER_SCRIPT}</body></html>')


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".tmp")
    pending.write_text(content, encoding="utf-8")
    pending.replace(path)


def published_news_text(card):
    """Return only the already public prose of a News card, not its source."""
    if card["format_code"] != "1":
        return None
    match = re.search(
        r'<main class="news">.*?<div class="body"><p>([^<]*)</p></div>',
        card["html"], flags=re.S,
    )
    return unescape(match[1]) if match else None


def save(state, root):
    root = Path(root)
    docs = root / "docs"
    apply_curated_titles(state["slots"])
    for card in state["slots"]:
        if card["format_code"] == "4":
            card["html"] = refresh_kippu_card(card)
        elif card["format_code"] == "6.2":
            card["html"] = refresh_prism_excerpt(card["html"])
        elif card["format_code"].startswith("5."):
            card["html"] = update_legacy_3d(card["html"], card["title"])
    path = root / "Qlist.txt"
    groups = topic_groups(path if path.is_file() else None)
    write(docs / "index.html", render_page(state["slots"], groups=groups))
    write(docs / "admin" / "categories.json", json.dumps(groups, ensure_ascii=False))
    cards = [{key: card[key] for key in ("key", "position", "title", "format_code", "format_label")}
             | {"source_archived": card.get("source_archived", False), "source_name": card.get("source_name"),
                "output_language": card.get("output_language", "it"),
                "published_news_text": published_news_text(card)} for card in state["slots"]]
    write(docs / "admin" / "feed.json", json.dumps(cards, ensure_ascii=False))
    for number in range(1, 5):
        (docs / f"page_{number}.html").unlink(missing_ok=True)
    save_state(state, root)


def save_state(state, root):
    write(Path(root) / "state_12.json", json.dumps(state, ensure_ascii=False, indent=2) + "\n")
