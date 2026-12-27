"""Preparazione del feed, conferma dopo deploy e anteprima locale."""
import argparse
import json
import os
import re
import sys
from collections import Counter
from html import unescape
from pathlib import Path

from drive_io import DriveManager, supported
from editorial_quality import approved_pqc, rendered_flags, source_flags
from expert_choice import VIDEO_METADATA, choose_and_adapt, parse_source, run_expert, update_legacy_3d
from editorial_titles import (
    collect_archive_edits, propose_title, read_memory, remember, source_title, write_title_summary,
)
from pager import initialize_feed, load, receipt, rotate_batch, save, save_state, today, write


def repair_legacy_news(state):
    """Recover a structured article previously mistaken for a carousel."""
    for item in state["slots"]:
        if item["format_code"] != "3" or not item["title"].startswith("TITOLO "):
            continue
        node = re.search(r'id="slides">(.*?)</script>', item["html"], re.S)
        if not node:
            continue
        slides = json.loads(node[1])["slides"]
        raw = "\n\n".join(slide["text"] for slide in slides if slide["text"])
        fields, _ = parse_source(raw)
        if "sommario" in fields:
            item.update(run_expert(choose_and_adapt(raw, "notizia", forced_choice="1")))


def prepare(drive, root):
    root = Path(root)
    state = load(root / "state_12.json")
    repair_legacy_news(state)
    initialize_feed(state, root / "index.html", drive.archive)
    for card in state["slots"]:
        code = card["format_code"]
        if code.startswith("5."):
            card["html"] = update_legacy_3d(card["html"], card["title"])
        has_video_metadata = VIDEO_METADATA.search(unescape(card["html"])) or any(
            VIDEO_METADATA.search(point) for point in (card.get("qwatdoku") or {}).get("points", [])
        )
        needs_refresh = (
            has_video_metadata
            or (code == "2" and 'className="quiz-badge"' not in card["html"])
            or (code == "4" and ('Are you Qwat enough to play?' not in card["html"]
                                or 'id="rewards"' in card["html"]))
        )
        needs_short_title = "short_title" not in card
        if not (needs_refresh or needs_short_title) or not card.get("source_archived") or not hasattr(drive, "archived_text_item"):
            continue
        item = drive.archived_text_item(card["key"])
        if not item:
            continue
        try:
            raw = drive.read(item)
            if needs_short_title:
                fields, _ = parse_source(raw)
                card["short_title"] = " ".join(fields.get("titolo-breve", "").split())
            if not needs_refresh:
                continue
            try:
                payload = choose_and_adapt(raw, card["title"], forced_choice=code,
                                           game_topic_override=card["title"] if code == "4" and len(card["title"]) <= 35 else None)
            except ValueError:
                if not has_video_metadata:
                    raise
                payload = choose_and_adapt(raw, card["title"], forced_choice="1")
            payload["title"] = card["title"]
            replacement = run_expert(payload)
        except (UnicodeError, ValueError) as exc:
            print(f'{card["title"]}: {exc} - scheda storica conservata.', file=sys.stderr)
        else:
            card.update(replacement)
    records = read_memory(drive)
    if hasattr(drive, "archived_title_sources"):
        collect_archive_edits(drive, records)
        tracked = {record.get("material") for record in records if record.get("origin") == "baseline"}
        for card in state["slots"]:
            if not card.get("source_archived") or card["key"] in tracked:
                continue
            archived = drive.archived_text_item(card["key"])
            if archived:
                try:
                    original = source_title(drive.read(archived))
                except (UnicodeError, ValueError):
                    continue
                if original:
                    remember(drive, origin="baseline", material=card["key"], format=card["format_code"],
                             after=original, version=archived["version"])
    title_report = Counter()
    quality_report = Counter()
    permitted = approved_pqc(root)

    def hold(item, flags):
        quality_report["schede_in_attesa"] += 1
        quality_report.update(flags)
        print(f'Controllo editoriale: {item["id"]} — {", ".join(sorted(flags))}; originale conservato in coda.', file=sys.stderr)

    entries = []
    seen = set(state["processed"])
    for item in drive.list_new():
        if not supported(item) or receipt(item) in seen:
            continue
        try:
            body = drive.read(item)
            key = receipt(item, body)
            if key in seen:
                continue
            permit_pqc = key in permitted
            if flags := source_flags(body, permit_pqc=permit_pqc):
                hold(item, flags)
                continue
            payload = choose_and_adapt(body, item["name"])
            entry = run_expert(payload) | {"key": key}
            if flags := rendered_flags(entry, payload["source"], permit_pqc=permit_pqc):
                hold(item, flags)
                continue
        except (UnicodeError, ValueError) as exc:
            print(f'{item["name"]}: {exc} — resta in coda.', file=sys.stderr)
            continue
        if (suggestion := propose_title(payload, records, title_report)) and suggestion != payload["title"]:
            replacement = run_expert(payload | {"title": suggestion}) | {"key": key}
            if flags := rendered_flags(replacement, payload["source"], permit_pqc=permit_pqc):
                quality_report["titoli_scartati"] += 1
                print(f'Controllo editoriale: titolo alternativo scartato ({", ".join(sorted(flags))}).', file=sys.stderr)
                # Preserve the already validated original, not the rejected rewrite.
                if title_report["generated"]:
                    title_report["generated"] -= 1
            else:
                entry = replacement
        if hasattr(drive, "archive_text"):
            drive.archive_text(key, body)
            entry["source_archived"] = True
            if hasattr(drive, "archived_title_sources"):
                archived = drive.archived_text_item(key)
                if archived and (original := source_title(body)):
                    remember(drive, origin="baseline", material=key, format=entry["format_code"],
                             after=original, version=archived["version"])
        entries.append(entry)
        seen.add(key)
    rotate_batch(state, entries, drive.archive)
    save(state, root)
    write_title_summary(title_report, records)
    print("Controllo editoriale:", json.dumps(dict(quality_report), ensure_ascii=False))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as stream:
            stream.write("\n## Controllo editoriale preventivo\n\n")
            stream.write(f"- Schede trattenute, originali in coda: {quality_report['schede_in_attesa']}\n")
            for reason, count in sorted(quality_report.items()):
                if reason != "schede_in_attesa":
                    stream.write(f"- {reason}: {count}\n")
    return len(entries)


def acknowledge(drive, root):
    state = load(Path(root) / "state_12.json")
    count = 0
    for item in drive.list_new():
        if not supported(item):
            continue
        known = receipt(item) in state["processed"]
        if not known:
            try:
                known = receipt(item, drive.read(item)) in state["processed"]
            except (UnicodeError, ValueError):
                continue
        if known:
            count += drive.acknowledge(item)
    return count


def mark_published(root):
    state = load(Path(root) / "state_12.json")
    published_on = today()
    for card in state["slots"]:
        card.setdefault("published_on", published_on)
    save_state(state, root)


class DemoDrive:
    """Sorgente locale con gli stessi metodi dell'adattatore Drive."""
    def __init__(self, root):
        self.root = root
        self.files = sorted((root / "new").glob("*.txt"))

    def list_new(self):
        return [{"id": file.name, "version": "1", "name": file.name,
                 "mimeType": "text/plain"} for file in self.files]

    def read(self, item):
        return (self.root / "new" / item["id"]).read_text(encoding="utf-8-sig")

    def archive(self, key, filename, html):
        target = self.root / "old" / filename
        if target.exists():
            if target.read_text(encoding="utf-8") == html:
                return
            target = target.with_name(f"{target.stem}_{key[:8]}{target.suffix}")
        write(target, html)


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check-drive", "prepare", "mark-published", "ack", "demo"])
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    if args.command == "demo":
        print(f"{prepare(DemoDrive(args.root), args.root)} card preparate.")
        return
    if args.command == "mark-published":
        mark_published(args.root)
        return
    drive = DriveManager()
    drive.validate()
    if args.command == "check-drive":
        print(f"Cartelle raggiungibili. {len(drive.list_new())} elementi in coda.")
    elif args.command == "prepare":
        print(f"{prepare(drive, args.root)} card preparate.")
    else:
        print(f"{acknowledge(drive, args.root)} sorgenti rimossi dalla coda.")


if __name__ == "__main__":
    cli()
