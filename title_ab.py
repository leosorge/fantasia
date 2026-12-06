"""Compare headline prompts or model results without writing to Drive or Pages."""
import argparse
from collections import Counter
import json
from pathlib import Path

from editorial_titles import RULES, SEEDS, propose_title, select_title_examples, title_model_settings
from expert_choice import choose_and_adapt


def compare(payload, corrections, *, generate=False):
    # Both arms keep the built-in examples. Only editorial corrections vary.
    arms = (("senza_correzioni", SEEDS), ("con_correzioni", [*SEEDS, *corrections]))
    result = {"originale": payload["title"], "formato": payload["format_code"]}
    for name, records in arms:
        selected = select_title_examples(payload, records)
        arm = {"esempi": len(selected), "correzioni": sum(r.get("origin") == "test" for r in selected)}
        if generate:
            report = Counter()
            candidate = propose_title(payload, records, report)
            arm["titolo"] = candidate or payload["title"]
            arm["esito"] = next((key for key in ("generated", "unchanged", "invalid", "error", "disabled")
                                 if report[key]), "unsupported")
        result[name] = arm
    return result


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, help="JSON with cases and corrections")
    parser.add_argument("--generate", action="store_true",
                        help="Send case excerpts and matching examples to the configured model")
    args = parser.parse_args()
    if args.generate and not all(title_model_settings()):
        parser.error("imposta FANTASIA_TITLE_MODEL_URL e FANTASIA_TITLE_MODEL")
    try:
        suite = json.loads(args.suite.read_text(encoding="utf-8"))
        corrections = suite["corrections"]
        if not isinstance(corrections, list) or not corrections:
            raise ValueError("serve almeno una correzione prima/dopo")
        if not all(isinstance(row, dict) and isinstance(row.get("format"), str)
                   and row["format"] in RULES
                   and all(isinstance(row.get(k), str) and row[k].strip() for k in ("before", "after"))
                   and row["before"].strip() != row["after"].strip() for row in corrections):
            raise ValueError("correzione non valida: indicare format, before e after")
        corrections = [row | {"origin": "test"} for row in corrections]
        cases = suite["cases"]
        if not isinstance(cases, list) or not cases:
            raise ValueError("serve almeno un caso")
        payloads = []
        for case in cases:
            if case["format"] not in RULES:
                raise ValueError("formato non supportato: usa 1, 2, 6.1 o 6.3")
            payloads.append(choose_and_adapt(case["source"], "prova A/B", forced_choice=case["format"]))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    rows = [compare(payload, corrections, generate=args.generate) for payload in payloads]
    print(json.dumps({"modalita": "modello" if args.generate else "solo recupero",
                      "casi": rows}, ensure_ascii=False, indent=2))
    if args.generate and any(row[arm]["esito"] not in {"generated", "unchanged"}
                             for row in rows for arm in ("senza_correzioni", "con_correzioni")):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
