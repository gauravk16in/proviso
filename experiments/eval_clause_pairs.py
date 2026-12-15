"""Exploratory rule-and-qualification audit on the public ContractNLI dev split."""
import json
from pathlib import Path

from .evaluate_context import evaluate

# Manually checked against annotation and clause text before reading arm selections.
# The two spans form the most direct rule + qualification pair for this question.
PAIRS = (
    (16, "nda-7", 10, 12, "project disclosure with a confidentiality obligation"),
    (17, "nda-5", 22, 23, "access for contract performance with a need-to-know limit"),
    (28, "nda-7", 12, 13, "disclosure permission with recipient safeguards"),
    (33, "nda-7", 35, 37, "disclosure permission with the necessary purpose limit"),
    (37, "nda-20", 93, 97, "return or destruction with retention for law or audit"),
    (64, "nda-20", 56, 58, "return with work-product and required retention exception"),
    (547, "nda-20", 33, 35, "return or destruction with automated backup exception"),
    (590, "nda-20", 85, 86, "return or destruction with one counsel copy exception"),
)
ARMS = ("bge", "calibrated_plain", "calibrated_graph")


def main():
    rows, _, _ = evaluate("dev", ["own", *ARMS])
    row_index = {(row["doc"], row["key"]): row for row in rows}
    cases = []
    for doc, key, rule, qualification, scope in PAIRS:
        row = row_index[doc, key]
        gold_pair = {rule, qualification}
        assert gold_pair <= set(row["gold"])
        missing = {
            arm: sorted(gold_pair - set(row["selected"][arm]))
            for arm in ARMS
        }
        cases.append({
            "document": doc, "question": key, "rule": rule,
            "qualification": qualification, "scope": scope, "missing": missing,
        })

    def paired_counts(cases, complete):
        plain, graph = ARMS[1:]
        control = [complete(case, plain) for case in cases]
        candidate = [complete(case, graph) for case in cases]
        paired = list(zip(control, candidate, strict=True))
        return {
            "cases": len(cases),
            "complete": {arm: sum(complete(case, arm) for case in cases) for arm in ARMS},
            "graph_only": paired.count((False, True)),
            "control_only": paired.count((True, False)),
        }

    # A wider check uses all upstream gold spans for positive, multi-span answers
    # on this question family. These annotations do not label legal roles.
    corpus = json.loads(Path("data/contract-nli/dev.json").read_text())
    questions = {pair[1] for pair in PAIRS}
    wide = []
    for document in corpus["documents"]:
        for key in sorted(questions):
            annotation = document["annotation_sets"][0]["annotations"][key]
            if annotation["choice"] == "Entailment" and len(annotation["spans"]) > 1:
                wide.append(row_index[document["id"], key])

    print(json.dumps({
        "pair_audit": paired_counts(cases, lambda case, arm: not case["missing"][arm]),
        "multispan_all_gold": paired_counts(
            wide, lambda row, arm: set(row["gold"]) <= set(row["selected"][arm])
        ),
        "pair_cases": cases,
    }, indent=2))


if __name__ == "__main__":
    main()
