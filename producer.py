"""Accoda brevi segnalazioni YouTube dai metadati raccolti da intersearQ."""
import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from qwatdoku import extract_qwatdoku, section_text
from drive_io import DriveManager
from expert_choice import clip, numeric_trail, section_questions
from translate_it import ItalianTranslator, TranslationError

HERE = Path(__file__).resolve().parent


def notify(video, translator):
    video_id = video["id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
        return None
    title, description = translator.translate(video["title"], video.get("description", ""))
    one_line = lambda text: " ".join(text.split())
    seconds = video["seconds"]
    metadata = (f'{one_line(video["channel"])} ha pubblicato questo video il {video["published"][:10]}. '
                f'Durata {seconds//60} min {seconds%60} s.')
    title = one_line(title)
    channel = one_line(video["channel"])
    date = video["published"][:10]
    description = "\n".join(
        f"— {line}" if re.fullmatch(
            r"TITOLO|FONTE|URL|SOMMARIO|TESTO|CAROUSEL|QUIZ|GIOCO|3D|FRASE[- ]SINTESI|FORMATO|CATEGORIE|QWATDOKU",
            line.strip(), re.I,
        ) else line
        for line in description.strip().splitlines()
    )
    introduction = f'Il video «{title}» è stato pubblicato su YouTube da {channel}.'
    content_summary = next(
        (line.strip() for line in re.split(r"(?<=[.!?])\s+|\n+", description)
         if len(line.strip()) >= 35 and not re.search(r"https?://", line)),
        "",
    )
    synopsis = clip(content_summary, 280) if content_summary else introduction
    year, month, day = map(int, date.split("-"))
    description_without_urls = re.sub(r"https?://\S+|www\.\S+", "", description)
    description_without_timestamps = re.sub(
        r"(?<!\w)(?:\d{1,2}:)?\d{1,2}:\d{2}(?!\w)", "", description_without_urls
    )
    metadata_facts = [
        f"Il video è stato pubblicato nell’anno {year}.",
        f"La durata del video è di {seconds} secondi.",
        f"Il giorno di pubblicazione è il {day} del mese.",
        f"Il mese di pubblicazione è il numero {month} dell’anno.",
    ]
    trail = numeric_trail("\n".join([description_without_timestamps, *metadata_facts]))
    expanded_metadata = " ".join(
        fact for fact in metadata_facts if any(
            question["t"].replace("___", question["o"][question["answer"]], 1) == fact
            for question in trail
        )
    )
    body = "\n\n".join(part for part in (introduction, description, expanded_metadata, metadata) if part)
    game = "\n\n".join(
        "\n".join([f'Frase: {question["t"].strip()}',
                   *(f"{letter}: {value}" for letter, value in question["o"].items()),
                   f'Risposta: {question["answer"]}'])
        for question in trail
    )
    if not section_questions(game, game=True):
        raise ValueError(f"Game-PIP incompleto per il video {video_id}")
    scene = clip(f"{title}. {synopsis}" if content_summary else title, 360)
    questions = [
        ("Su quale piattaforma è uscito il video?", ("Vimeo", "YouTube", "Twitch"), "B", introduction),
        ("Quale canale ha pubblicato il video?", (channel, "Il canale non è indicato", "Un canale senza nome"), "A", introduction),
        ("In quale anno è stato pubblicato?", (year - 1, year + 1, year), "C", f"La data di pubblicazione è {date}."),
        ("In quale mese è stato pubblicato?", (1 + month % 12, month, 1 + (month + 1) % 12), "B", f"La data di pubblicazione è {date}."),
        ("Quanto dura il video?", (seconds, seconds + 30, seconds + 60), "A", f"Il video dura {seconds} secondi."),
    ]
    quiz = "\n\n".join(
        "\n".join([f"Domanda: {prompt}", *(f"{letter}: {option}" for letter, option in zip("ABC", options)),
                   f"Risposta: {answer}", f"Spiegazione: {explanation}"])
        for prompt, options, answer, explanation in questions
    )
    if len(section_questions(quiz)) != 5:
        raise ValueError(f"Quiz incompleto per il video {video_id}")
    categories = dict.fromkeys(tag["category"] for tag in video.get("tags", []) if tag.get("category"))
    sections = [
        ("TITOLO", title),
        ("FONTE", f"https://www.youtube.com/watch?v={video_id}"),
        ("CATEGORIE", "\n".join(categories)),
        ("SOMMARIO", synopsis),
        ("TESTO", body),
        ("CAROUSEL", f"Il tema del video\n{synopsis}\n\n"
                     f"La pubblicazione\nIl video è uscito sul canale {channel} il {date}.\n\n"
                     f"La durata\nIl video dura {seconds//60} minuti e {seconds%60} secondi."),
        ("QUIZ", quiz),
        ("GIOCO", game),
        ("3D", f"Scena: {scene}\nSoggetto: {title}\nDidascalia: {synopsis}"),
        ("FRASE-SINTESI", synopsis),
    ]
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
