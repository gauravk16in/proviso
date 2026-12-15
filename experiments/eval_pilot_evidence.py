"""Score frozen exact-evidence examples with both the old and new local Ask path."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

from proviso_app.nda_ask import review
from proviso_app.server import segment_text


def load_baseline(path):
    spec = importlib.util.spec_from_file_location("baseline_nda_ask", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.review


def pages(text):
    return [{"number": 1, "spans": [
        {"id": i, "start": a, "end": b, "text": text[a:b]}
        for i, (a, b) in enumerate(segment_text(text))
    ]}]


def score(case, run):
    result = run(pages(case["text"]), case["question"])
    passages = [span for group in result["groups"] for span in group["passages"]]
    assert all(case["text"][span["start"]:span["end"]] == span["text"] for span in passages)
    wording = " ".join(span["text"] for span in passages).casefold()
    missing_rule = [item for item in case["governing"] if item.casefold() not in wording]
    missing_qualifier = [item for item in case["qualifiers"] if item.casefold() not in wording]
    extraneous = [item for item in case["excluded"] if item.casefold() in wording]
    return {"governing": not missing_rule, "qualifiers": not missing_qualifier,
            "both": not (missing_rule or missing_qualifier), "extraneous": extraneous,
            "abstained": not passages,
            "missing_governing": missing_rule, "missing_qualifiers": missing_qualifier}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())
    methods = {"candidate": review}
    if args.baseline:
        methods["baseline"] = load_baseline(args.baseline)
    rows = [{**{"id": case["id"]}, **{name: score(case, run) for name, run in methods.items()}} for case in cases]
    positive_ids = {case["id"] for case in cases if case["governing"] or case["qualifiers"]}
    positive = [row for row in rows if row["id"] in positive_ids]
    negative = [row for row in rows if row["id"] not in positive_ids]
    counts = {name: {key: sum(row[name][key] for row in positive) for key in ("governing", "qualifiers", "both")}
              | {"extraneous": sum(bool(row[name]["extraneous"]) for row in rows),
                 "negative_abstentions": sum(row[name]["abstained"] for row in negative)} for name in methods}
    print(json.dumps({"cases": len(cases), "positive": len(positive), "negative": len(negative), "counts": counts, "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
