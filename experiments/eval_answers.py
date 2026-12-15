
import json
import os
import time

from pathlib import Path
from getpass import getpass
from typing import Literal
from functools import lru_cache
from statistics import mean

from google import genai
from google.genai import types
from pydantic import BaseModel


ROOT = Path(__file__).resolve().parent.parent

MODEL = "gemini-3.5-flash-lite"
ALPHA = 0.75
K = 5
TOKEN_BUDGET = 512

data = json.loads(
    (ROOT / "data/contract-nli/dev.json").read_text()
)

rankings = json.loads(
    (ROOT / "runs/dev_rankings.json").read_text()
)

paths = json.loads(
    (ROOT / "runs/dev_graph_paths_v2.json").read_text()
)

documents = {
    str(doc["id"]): doc
    for doc in data["documents"]
}

graph_lookup = {
    (str(row["document_id"]), row["hypothesis_id"]):
        row["paths"]
    for row in paths
}


# 1. Gemini configuration

class LegalAnswer(BaseModel):
    label: Literal[
        "Entailment",
        "Contradiction",
        "NotMentioned"
    ]

    evidence_ids: list[int]
    explanation: str


api_key = (
    os.getenv("GEMINI_API_KEY")
    or getpass("Enter Gemini API key: ")
)

client = genai.Client(api_key=api_key)

SYSTEM_PROMPT = """
You are a contract natural language inference system.

Evaluate the hypothesis using only the supplied contract text.

Entailment: the evidence supports the hypothesis.
Contradiction: the evidence contradicts the hypothesis.
NotMentioned: the evidence establishes neither.

Consider all relevant conditions, exceptions and qualifications.
Cite all supplied spans necessary to justify your answer.
Never invent evidence or legal facts.
Keep your explanation concise.
"""

CONFIG = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    temperature=0,
    max_output_tokens=768,
    thinking_config=types.ThinkingConfig(
        thinking_level="minimal"
    ),
    response_mime_type="application/json",
    response_json_schema=LegalAnswer.model_json_schema()
)


# 2. Graph-aware ranking

def graph_rank(row):

    key = (
        str(row["document_id"]),
        row["hypothesis_id"]
    )

    scores = row["scores"]
    adjusted = scores.copy()

    for seed, relation, target in graph_lookup[key]:

        if relation != "HAS_SUBCLAUSE":
            continue

        boost = ALPHA * max(
            0, scores[seed] - scores[target]
        )

        adjusted[target] = max(
            adjusted[target],
            scores[target] + boost
        )

    return sorted(
        row["ranking"],
        key=lambda i: adjusted[i],
        reverse=True
    )


# 3. Build evidence context

def format_context(spans, selected):

    return "\n\n".join(
        f"[Span {i}]\n{spans[i]}"
        for i in sorted(selected)
    )


@lru_cache(maxsize=4096)
def count_tokens(context):

    result = client.models.count_tokens(
        model=MODEL,
        contents=context
    )

    return result.total_tokens


def budgeted_context(spans, ranked):

    selected = ranked[:K]

    while selected:

        context = format_context(spans, selected)

        if count_tokens(context) <= TOKEN_BUDGET:
            return selected, context

        # Remove the lowest-ranked selected span
        selected = selected[:-1]

    return [], ""


def full_context(document):

    # Preserve the entire original contract,
    # inserting span identifiers at their start offsets.
    text = document["text"]

    offsets = [
        (start, i)
        for i, (start, end) in enumerate(document["spans"])
    ]

    for start, i in sorted(offsets, reverse=True):

        text = (
            text[:start]
            + f"\n[Span {i}]\n"
            + text[start:]
        )

    return text


# 4. Generate and measure answers

@lru_cache(maxsize=4096)
def ask_gemini(hypothesis, context):

    start = time.perf_counter()

    response = client.models.generate_content(
        model=MODEL,
        contents=(
            f"Hypothesis:\n{hypothesis}\n\n"
            f"Contract evidence:\n{context}"
        ),
        config=CONFIG
    )

    latency = time.perf_counter() - start

    answer = LegalAnswer.model_validate_json(response.text)

    usage = response.usage_metadata

    input_tokens = usage.prompt_token_count or 0

    output_tokens = (
        (usage.candidates_token_count or 0)
        + (usage.thoughts_token_count or 0)
    )

    cost = (
        input_tokens * 0.30
        + output_tokens * 2.50
    ) / 1_000_000

    return {
        "label": answer.label,
        "citations": answer.evidence_ids,
        "explanation": answer.explanation,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency": latency,
        "cost": cost
    }


# 5. Select pilot questions without using gold answers

changed = []
unchanged = []

for row in rankings:

    vector = set(row["ranking"][:K])
    graph = set(graph_rank(row)[:K])

    if vector != graph:
        changed.append(row)
    else:
        unchanged.append(row)

pilot = changed[:3] + unchanged[:3]

print("\n===== PROVISO ANSWER BENCHMARK =====")
print("Model:", MODEL)
print("Pilot questions:", len(pilot))
print("Evidence budget:", TOKEN_BUDGET, "tokens")

results = []


# 6. Evaluate the three methods

for index, row in enumerate(pilot, 1):

    doc_id = str(row["document_id"])
    key = row["hypothesis_id"]

    document = documents[doc_id]

    hypothesis = data["labels"][key]["hypothesis"]

    spans = [
        document["text"][start:end]
        for start, end in document["spans"]
    ]

    vector_ids, vector_text = budgeted_context(
        spans, row["ranking"]
    )

    graph_ids, graph_text = budgeted_context(
        spans, graph_rank(row)
    )

    methods = {
        "Vector": (vector_ids, vector_text),
        "Proviso": (graph_ids, graph_text),
        "FullContext": (
            list(range(len(spans))),
            full_context(document)
        )
    }

    annotation = document["annotation_sets"][0][
        "annotations"
    ][key]

    gold_label = annotation["choice"]
    gold_spans = set(annotation["spans"])

    print(f"\n[{index}/{len(pilot)}] Contract {doc_id}")
    print("Hypothesis:", hypothesis)
    print("Gold label:", gold_label)

    for name, (selected, context) in methods.items():

        print(f"\n  Running {name}...", flush=True)

        answer = ask_gemini(hypothesis, context)

        citations = set(answer["citations"])

        citation_recall = (
            len(citations & gold_spans) / len(gold_spans)
            if gold_spans else None
        )

        result = {
            "document_id": doc_id,
            "hypothesis_id": key,
            "method": name,
            "retrieved": selected,
            "gold_label": gold_label,
            "gold_spans": sorted(gold_spans),
            "correct": answer["label"] == gold_label,
            "valid_citations": citations.issubset(selected),
            "citation_recall": citation_recall,
            **answer
        }

        results.append(result)

        print("  Prediction:", answer["label"])
        print("  Correct:", result["correct"])
        print("  Citations:", answer["citations"])
        print("  Input tokens:", answer["input_tokens"])
        print(f"  API latency: {answer['latency']:.2f}s")
        print(f"  Cost estimate: ${answer['cost']:.6f}")

        # Save after each completed result
        output = ROOT / "runs/answer_pilot.json"

        output.write_text(
            json.dumps(results, indent=2)
        )


# 7. Display benchmark summary

print("\n===== ANSWER BENCHMARK SUMMARY =====")

for method in ["Vector", "Proviso", "FullContext"]:

    rows = [
        r for r in results
        if r["method"] == method
    ]

    recalls = [
        r["citation_recall"]
        for r in rows
        if r["citation_recall"] is not None
    ]

    print(f"\n{method}")
    print(f"  Accuracy: {mean(r['correct'] for r in rows):.2%}")

    if recalls:
        print(f"  Citation recall: {mean(recalls):.2%}")

    print(f"  Valid citations: {mean(r['valid_citations'] for r in rows):.2%}")
    print(f"  Avg input tokens: {mean(r['input_tokens'] for r in rows):.1f}")
    print(f"  Avg API latency: {mean(r['latency'] for r in rows):.2f}s")
    print(f"  Est. cost/question: ${mean(r['cost'] for r in rows):.6f}")


print("\nActual unique generation calls:",
      ask_gemini.cache_info().misses)

print("Reused identical prompts:",
      ask_gemini.cache_info().hits)

print("\nResults saved: runs/answer_pilot.json")
