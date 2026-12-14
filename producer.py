"""Accoda brevi segnalazioni YouTube dai metadati raccolti da intersearQ."""
import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from qwatdoku import extract_qwatdoku, section_text
from drive_io import DriveManager
from expert_choice import (
    clip, complete_quiz, editorial_sentences, numeric_trail, short_pip_topic, strip_video_metadata,
)
from translate_it import ItalianTranslator, TranslationError

HERE = Path(__file__).resolve().parent


def notify(video, translator):
    video_id = video["id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
        return None
    title, description = translator.translate(video["title"], video.get("description", ""))
    one_line = lambda text: " ".join(text.split())
    title = one_line(title)
    description = strip_video_metadata(description)
    description = "\n".join(
        f"— {line}" if re.fullmatch(
            r"TITOLO|TITOLO[- ]BREVE|FONTE|URL|SOMMARIO|TESTO|CAROUSEL|QUIZ|GIOCO|3D|FRASE[- ]SINTESI|FORMATO|CATEGORIE|QWATDOKU",
            line.strip(), re.I,
        ) else line
        for line in description.strip().splitlines()
    )
    facts = editorial_sentences(description)
    if not any(len(fact) >= 12 for fact in facts):
        return None
    content_summary = next((fact for fact in facts if len(fact) >= 35), facts[0])
    synopsis = clip(content_summary, 280)
    source = f"https://www.youtube.com/watch?v={video_id}"
    trail = numeric_trail(description)
    game = "\n\n".join(
        "\n".join([f'Frase: {question["t"].strip()}',
                   *(f"{letter}: {value}" for letter, value in question["o"].items()),
                   f'Risposta: {question["answer"]}'])
        for question in trail
    )
    scene = clip(f"{title}. {synopsis}", 360)
    carousel = "\n\n".join(f"{clip(fact, 60)}\n{fact}" for fact in facts[:5])
    quiz = "\n\n".join(
        "\n".join([f'Domanda: {question["t"]}',
                   *(f"{letter}: {option}" for letter, option in zip("ABC", question["o"])),
                   f'Risposta: {"ABC"[question["answer"]]}',
                   f'Spiegazione: {question["explanation"]}'])
        for question in complete_quiz([], title, description, source)
    )
    categories = dict.fromkeys(tag["category"] for tag in video.get("tags", []) if tag.get("category"))
    sections = [
        ("TITOLO", title),
        ("FONTE", source),
        ("CATEGORIE", "\n".join(categories)),
        ("SOMMARIO", synopsis),
        ("TESTO", description),
        ("QUIZ", quiz),
        ("3D", f"Scena: {scene}\nSoggetto: {title}\nDidascalia: {synopsis}"),
        ("FRASE-SINTESI", synopsis),
    ]
    if len(facts) >= 3:
        sections.append(("CAROUSEL", carousel))
    if len(trail) == 3:
        game_title = (short_pip_topic(title) or short_pip_topic(" ".join([title, *facts]))
                      or "La sfida dei tre numeri")
        sections.insert(1, ("TITOLO-BREVE", game_title))
        sections.append(("GIOCO", game))
    if qwatdoku := extract_qwatdoku(title, description):
        sections.append(("QWATDOKU", section_text(qwatdoku).split("\n", 1)[1]))
    return "\n\n".join(f"{heading}\n{value}".rstrip() for heading, value in sections) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channels")
    parser.add_argument("--max-new", default=3, type=int)
    args = parser.parse_args()
    if args.max_new < 1:
        parser.error("--max-new deve essere almeno 1")
    drive = DriveManager()
    drive.validate()
    with TemporaryDirectory() as temporary:
        result = Path(temporary) / "videos.json"
        command = ["node", str(HERE / "intersearQ.mjs"), "--json", "--output", str(result)]
        if args.channels:
            command += ["--channels", args.channels]
        subprocess.run(command, check=True)
        videos = json.loads(result.read_text(encoding="utf-8"))
    count = 0
    translator = ItalianTranslator()
    for video in videos:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video["id"]) or drive.has_video(video["id"]):
            continue
        try:
            content = notify(video, translator)
        except TranslationError as exc:
            print(f'Video {video["id"]} non accodato: {exc}.')
            continue
        if content and drive.enqueue_video(video["id"], f'youtube_{video["id"]}.txt', content):
            count += 1
            if count == args.max_new:
                break
    print(f"{count} segnalazioni accodate.")


if __name__ == "__main__":
    main()
