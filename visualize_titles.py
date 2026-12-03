"""Generate an offline title map and TensorFlow Projector exports."""
import argparse
import csv
import json
import re
import subprocess
from itertools import cycle
from pathlib import Path

import numpy as np
import onnxruntime as ort
import plotly.graph_objects as go
from tokenizers import Tokenizer


def read_slots(revision):
    return json.loads(subprocess.check_output(
        ["git", "show", f"{revision}:state_12.json"]
    ))["slots"]


def embed(titles, model):
    tokenizer = Tokenizer.from_file(str(model / "tokenizer.json"))
    tokenizer.enable_padding()
    tokenizer.enable_truncation(128)
    tokens = tokenizer.encode_batch(titles)
    mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
    inputs = {
        "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
        "attention_mask": mask,
        "token_type_ids": np.array([t.type_ids for t in tokens], dtype=np.int64),
    }
    session = ort.InferenceSession(str(model / "model_quint8_avx2.onnx"),
                                   providers=["CPUExecutionProvider"])
    states = session.run(None, {i.name: inputs[i.name] for i in session.get_inputs()})[0]
    vectors = (states * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def words(title):
    return set(re.findall(r"\w{3,}", title.casefold()))


def render(before, after, model, output):
    output.mkdir(parents=True, exist_ok=True)
    proposed = {slot["key"]: slot["title"] for slot in after}
    rows = [{"position": s["position"], "format": s["format_label"],
             "code": s["format_code"], "version": version, "title": title}
            for s in before if s["key"] in proposed
            for version, title in [("Prima", s["title"]), ("Dopo", proposed[s["key"]])]]
    if len(rows) < 4:
        raise ValueError("Occorrono almeno due schede presenti in entrambe le versioni")
    vectors = embed([row["title"] for row in rows], model)
    np.savetxt(output / "vectors.tsv", vectors, delimiter="\t", fmt="%.9g")
    with (output / "metadata.tsv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    centered = vectors - vectors.mean(axis=0)
    u, singular, _ = np.linalg.svd(centered, full_matrices=False)
    coords = u[:, :2] * singular[:2]
    variance = singular**2 / (singular**2).sum()
    cosine = vectors @ vectors.T
    colors = ["#237d71", "#b2531f", "#235aab", "#a93161", "#6343a2", "#426476", "#706316"]
    fig = go.Figure()
    for i in range(0, len(rows), 2):
        fig.add_scatter(x=coords[i:i+2, 0], y=coords[i:i+2, 1], mode="lines",
                        line={"color": "#a7adb3", "width": 1}, hoverinfo="skip", showlegend=False)
    formats = list(dict.fromkeys(row["format"] for row in rows))
    for label, color in zip(formats, cycle(colors)):
        ids = [i for i, row in enumerate(rows) if row["format"] == label]
        fig.add_scatter(x=coords[ids, 0], y=coords[ids, 1], name=label, mode="markers",
                        text=[rows[i]["title"] for i in ids], customdata=ids,
                        marker={"color": color, "size": 12,
                                "symbol": ["circle-open" if i % 2 == 0 else "diamond" for i in ids]},
                        hovertemplate="%{text}<extra>%{fullData.name}</extra>")
    fig.update_layout(template="plotly_white", height=650, dragmode="pan",
                      margin={"t": 15, "l": 60, "r": 20, "b": 50},
                      xaxis_title=f"PC1 · {variance[0]:.1%}", yaxis_title=f"PC2 · {variance[1]:.1%}")
    rankings = []
    for i, row in enumerate(rows):
        candidates = [j for j in range(0, len(rows), 2)
                      if j // 2 != i // 2 and rows[j]["code"] == row["code"]]
        lexical = {j: len(words(row["title"]) & words(rows[j]["title"] + " " + rows[j+1]["title"]))
                   for j in candidates}
        rankings.append({
            "row": row,
            "vector": [[rows[j+1]["title"], round(float(cosine[i, j]), 3)]
                       for j in sorted(candidates, key=lambda j: -cosine[i, j])[:4]],
            "lexical": [[rows[j+1]["title"], lexical[j]]
                        for j in sorted(candidates, key=lambda j: -lexical[j])[:4]],
            "pair": round(float(cosine[i, i ^ 1]), 3),
        })
    data = json.dumps(rankings, ensure_ascii=False).replace("<", "\\u003c")
    script = """
const data = __DATA__;
const picker = document.getElementById('picker');
data.forEach(({row}, i) => picker.add(new Option(row.position + ' · ' + row.version + ' · ' + row.title, i)));
function select(i) {
  picker.value = i;
  const entry = data[i];
  document.getElementById('pair').textContent = 'Coseno prima/dopo: ' + entry.pair;
  for (const key of ['vector', 'lexical']) {
    const list = document.getElementById(key);
    list.replaceChildren();
    for (const [title, score] of entry[key]) {
      const li = document.createElement('li');
      li.textContent = title + ' (' + score + ')';
      list.append(li);
    }
    if (!entry[key].length) list.textContent = 'Nessun altro precedente dello stesso formato.';
  }
}
picker.addEventListener('change', () => select(Number(picker.value)));
document.getElementById('{plot_id}').on('plotly_click', e => {
  const i = e.points[0]?.customdata;
  if (Number.isInteger(i)) select(i);
});
select(0);
""".replace("__DATA__", data)
    graph = fig.to_html(full_html=False, include_plotlyjs=True, post_script=script,
                        config={"scrollZoom": True, "displaylogo": False}, div_id="title-map")
    heading = f"""<!doctype html><html lang="it"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FANTASIA · Mappa dei titoli</title>
<style>
body{{font:16px system-ui;color:#17233a;background:#f5f7fa;margin:auto;max-width:1180px;padding:24px}}
select{{font:inherit;width:100%;padding:8px}} section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}}
article{{background:white;padding:12px 20px;border-radius:8px}} li{{margin-bottom:8px}}
</style>
<h1>FANTASIA · Mappa dei titoli</h1>
<p>{len(rows)//2} coppie · Cerchio vuoto: prima. Rombo pieno: dopo. Clicca un punto o scegli un titolo.</p>
<label for="picker">Titolo da esplorare</label><select id="picker"></select>
<p id="pair" aria-live="polite"></p>
<section><article><h2>Ricerca vettoriale</h2><ol id="vector"></ol></article>
<article><h2>Ricerca lessicale</h2><ol id="lexical"></ol></article></section>
<p>Il confronto usa i titoli precedenti dello stesso formato. Il coseno è calcolato sui vettori
originali. La PCA è una proiezione esplorativa.</p>
"""
    (output / "FANTASIA-mappa-titoli.html").write_text(heading + graph + "</html>", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", default="4a49709")
    parser.add_argument("--after", default="81510c9")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(read_slots(args.before), read_slots(args.after), args.model_dir, args.output)
