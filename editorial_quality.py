"""Conservative gate for new queued material. A hold never deletes the source."""
import json
import re
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urlsplit

from expert_choice import parse_source

PQC = re.compile(
    r"\bpost[-\s‐‑‒–—]?quant(?:um|istic[oaie]|ique[s]?|ic[oa]s?|en)\b|"
    r"\bpost[-\s‐‑‒–—]?cu[aá]ntic[oa]s?\b|耐量子暗号|后量子密码|後量子密碼|"
    r"\bpostquantumcryptography\b|\bPQC\b|\bquantum[-\s‐‑‒–—]?safe\b|"
    r"\b(?:ML[- ]?KEM|ML[- ]?DSA|SLH[- ]?DSA)\b", re.I
)
MODEL = re.compile(r"<(?:unk|pad|s|/s)>", re.I)
PROMO = re.compile(
    r"\b(?:offerta di natale|iscriviti (?:ora|adesso)|sconto sulle iscrizioni|"
    r"codice sconto|buy now|subscribe now|limited.time offer)\b", re.I
)
BOILER = re.compile(
    r"\b(?:unisciti a questo canale|affiliate disclosure|amazon associate|"
    r"vuoi migliorare la tua conoscenza del mercato azionario|"
    r"non è un consiglio finanziario|not financial advice|"
    r"subscribe to (?:the|this) channel|join this channel)\b", re.I
)
PLACEHOLDER = re.compile(r"sostituire\s+con|\b(?:placeholder|da\s+inserire|TODO)\b", re.I)


def valid_declared_url(value):
    # A missing optional source is not a malformed declared source.
    if not value:
        return True
    if re.search(r"\s|[<>]", value) or PLACEHOLDER.search(value):
        return False
    try:
        p = urlsplit(value)
        return p.scheme in {"http", "https"} and bool(p.hostname) and p.username is None
    except ValueError:
        return False


def youtube_source(value):
    try:
        return urlsplit(value).hostname in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
    except ValueError:
        return False


def repeated_headline(text):
    words = re.findall(r"[^\W_]+", text.casefold())
    return any(len(set(words[i:i+4])) == 1 for i in range(len(words)-3))


def repeated(text):
    tags = Counter(x.casefold() for x in re.findall(r"#[\w]+", text))
    if max(tags.values(), default=0) >= 4:
        return True
    words = re.findall(r"[^\W_]+", text.casefold())
    if len(words) < 20:
        return False
    for n in (3, 4):
        counts = Counter(tuple(words[i:i+n]) for i in range(len(words)-n+1))
        count = max(counts.values(), default=0)
        if count >= 8 and count * n / len(words) >= 0.18:
            return True
    return False


def contains_pqc(text):
    # URL IDs and paths are not editorial text.
    return bool(PQC.search(re.sub(r"https?://[^\s<>]+", "", text)))


def source_flags(raw, *, permit_pqc=False):
    fields, body = parse_source(raw)
    title = fields.get("titolo", fields.get("title", ""))
    summary = fields.get("sommario", "")
    url = fields.get("fonte", fields.get("url", ""))
    flags = set()
    if not valid_declared_url(url):
        flags.add("fonte_non_valida")
    # Apply editorial scope to the entire source, including generated sections.
    if not permit_pqc and contains_pqc(raw):
        flags.add("tema_post_quantum_non_richiesto")
    if youtube_source(url):
        if MODEL.search(title+" "+summary+" "+body):
            flags.add("token_modello")
        if repeated_headline(title) or repeated(title) or repeated(summary) or repeated(body):
            flags.add("ripetizione")
        if PROMO.search(title+" "+summary) or BOILER.search(title+" "+summary):
            flags.add("sommario_promozionale")
    return flags


class Rendered(HTMLParser):
    """Read only visible strings and application/json, not JS/CSS template code."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.mode = None
        self.visible = []
        self.json = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"style", "script"}:
            self.mode = "json" if tag == "script" and attrs.get("type") == "application/json" else "skip"
        if attrs.get("aria-label"):
            self.visible.append(attrs["aria-label"])
    def handle_endtag(self, tag):
        if tag in {"style", "script"}:
            self.mode = None
    def handle_data(self, data):
        if self.mode == "json":
            self.json.append(data)
        elif self.mode is None and data.strip():
            self.visible.append(data)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def rendered_flags(entry, source, *, permit_pqc=False):
    p = Rendered()
    p.feed(entry.get("html", ""))
    payload = []
    malformed = False
    for value in p.json:
        try:
            payload.append(json.loads(value))
        except (ValueError, TypeError):
            malformed = True
    texts = [entry.get("title", ""), *p.visible, *strings(payload)]
    flags = set()
    if not permit_pqc and any(contains_pqc(s) for s in texts):
        flags.add("tema_post_quantum_non_richiesto")
    if youtube_source(source):
        if malformed:
            flags.add("payload_non_valido")
        if repeated_headline(entry.get("title", "")):
            flags.add("ripetizione")
        for t in texts:
            if MODEL.search(t):
                flags.add("token_modello")
            if repeated(t):
                flags.add("ripetizione")
            if PROMO.search(t) or BOILER.search(t):
                flags.add("testo_promozionale")
        if entry.get("format_code") == "7":
            points = [v for x in payload if isinstance(x, dict) for v in x.get("points", []) if isinstance(v, str)]
            if len(points) != 8:
                flags.add("indizi_non_verificati")
            if any(re.fullmatch(r"\s*(?:#[\w]+\s*)+", t) for t in points):
                flags.add("indizi_hashtag")
    return flags


def approved_pqc(root):
    """Only operator-controlled exact receipt keys can override the default."""
    path = root / "editorial-quality-approvals.json"
    if not path.exists():
        return set()
    values = json.loads(path.read_text(encoding="utf-8")).get("post_quantum_receipts", [])
    if not isinstance(values, list) or not all(isinstance(v, str) and re.fullmatch(r"[a-f0-9]{64}", v) for v in values):
        raise ValueError("editorial-quality-approvals.json: ricevute post-quantum non valide")
    return set(values)
