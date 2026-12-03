"""Audit old_txt and give dated memory records human-readable names."""
from collections import Counter
from datetime import date
import json
import re
import subprocess

from expert_choice import parse_source


def publication_dates(root):
    dates = {}
    commits = subprocess.check_output(
        ["git", "log", "--format=%H", "--", "state_12.json"], cwd=root, text=True
    ).splitlines()
    for commit in commits:
        snapshot = subprocess.run(
            ["git", "show", f"{commit}:state_12.json"], cwd=root, capture_output=True
        )
        if snapshot.returncode == 0:
            for card in json.loads(snapshot.stdout).get("slots", []):
                if published := card.get("published_on"):
                    dates.setdefault(card["key"], (published, card["title"]))
    return dates


def audit_and_rename(drive, dates, source_names=None):
    if source_names is None:
        source_names = {}
    counts = Counter()
    items = list(drive.text_archive_items())
    names = {item["name"] for item in items}
    for item in items:
        counts["file"] += 1
        name = item["name"]
        memory = name.startswith("fantasia-titoli-") or (
            item.get("appProperties") or {}).get("fantasiaTitleMemory") == "1"
        try:
            body = drive.read(item)
            if memory:
                event = json.loads(body)
                if not isinstance(event, dict) or not isinstance(event.get("after"), str):
                    raise ValueError("Record incompleto")
            else:
                fields, _ = parse_source(body)
                counts["sorgente_con_titolo" if fields.get("titolo") or fields.get("title")
                       else "altri_testi"] += 1
        except (UnicodeError, ValueError):
            counts["illeggibili"] += 1
            continue
        key = name.removesuffix(".txt")
        if memory:
            counts["memoria"] += 1
            if not name.startswith("fantasia-titoli-"):
                continue
            publication = dates.get(event.get("material"))
        else:
            saved_key = (item.get("appProperties") or {}).get("fantasiaTextKey")
            if saved_key:
                source_names[saved_key] = name
                continue
            if not re.fullmatch(r"[0-9a-f]{64}", key):
                continue
            publication = dates.get(key)
        if not publication:
            counts["senza_data_di_pubblicazione"] += 1
            continue
        stamp, title = publication
        words = re.findall(r"[^\W_]+", title.casefold())[:5]
        if not words:
            counts["senza_titolo_utilizzabile"] += 1
            continue
        day = date.fromisoformat(stamp).strftime("%d%m%y")
        stem = f"fantasia-{'-'.join(words)[:65]}-{day}"
        target = f"{stem}.txt"
        if target in names:
            target = f"{stem}-{key.rsplit('-', 1)[-1][:8]}.txt"
        drive.rename_archived_text(item, target, key, memory=memory)
        if not memory:
            source_names[key] = target
        names.add(target)
        counts["rinominati"] += 1
    return dict(counts)
