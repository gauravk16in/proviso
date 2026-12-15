
import json
import os
import time

from pathlib import Path
from getpass import getpass
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel


ROOT = Path(__file__).resolve().parent.parent

MODEL = "gemini-3.5-flash-lite"

# Load our first legal document
data = json.loads(
    (ROOT / "data/contract-nli/train.json").read_text()
)

document = data["documents"][0]

spans = [
    document["text"][start:end]
    for start, end in document["spans"]
]

hypothesis = (
    "Receiving Party shall destroy or return some "
    "Confidential Information upon the termination "
    "of Agreement."
)

# Evidence retrieved by our vector baseline
selected = [45, 39, 20, 19, 30]

context = "\n\n".join(
    f"[Span {i}]\n{spans[i]}"
    for i in sorted(selected)
)


# Define the expected output structure
class LegalAnswer(BaseModel):

    label: Literal[
        "Entailment",
        "Contradiction",
        "NotMentioned"
    ]

    evidence_ids: list[int]
    explanation: str


# Initialize Gemini
api_key = (
    os.getenv("GEMINI_API_KEY")
    or getpass("Enter Gemini API key: ")
)

client = genai.Client(api_key=api_key)


SYSTEM_PROMPT = """
You are a contract natural language inference system.

Evaluate the hypothesis using only the supplied
contract evidence.

Labels:
- Entailment: the contract supports the hypothesis.
- Contradiction: the contract contradicts the hypothesis.
- NotMentioned: the evidence establishes neither.

Cite only span IDs supplied in the context.
Do not invent evidence or legal facts.
Keep your explanation concise.
"""


print("\n===== PROVISO LEGAL REASONING =====")
print("Model:", MODEL)
print("Contract:", document["id"])
print("Retrieved spans:", selected)

print("\nHypothesis:")
print(hypothesis)

print("\nGenerating answer...", flush=True)

start = time.perf_counter()

response = client.models.generate_content(
    model=MODEL,

    contents=(
        f"Hypothesis:\n{hypothesis}\n\n"
        f"Contract evidence:\n{context}"
    ),

    config=types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=0,
        max_output_tokens=768,

        thinking_config=types.ThinkingConfig(
            thinking_level="minimal"
        ),

        response_mime_type="application/json",
        response_json_schema=LegalAnswer.model_json_schema()
    )
)

latency = time.perf_counter() - start

answer = LegalAnswer.model_validate_json(response.text)


# Display the answer
print("\n===== GEMINI ANSWER =====")
print("Prediction:", answer.label)
print("Citations:", answer.evidence_ids)
print("Explanation:", answer.explanation)


# Validate citations
valid = set(answer.evidence_ids).issubset(selected)

print("\n===== CITED EVIDENCE =====")

for span_id in answer.evidence_ids:

    if span_id in selected:

        print(f"\nSpan {span_id}:")
        print(spans[span_id])

print("\nValid citation IDs:", valid)


# Measure token usage
usage = response.usage_metadata

input_tokens = usage.prompt_token_count or 0
output_tokens = usage.candidates_token_count or 0
thinking_tokens = usage.thoughts_token_count or 0

cost = (
    input_tokens * 0.30
    + (output_tokens + thinking_tokens) * 2.50
) / 1_000_000


print("\n===== PERFORMANCE =====")

print("Input tokens:", input_tokens)
print("Output tokens:", output_tokens)
print("Thinking tokens:", thinking_tokens)

print(f"LLM latency: {latency:.2f}s")
print(f"Estimated paid cost: ${cost:.6f}")


# Gold answer: evaluation only
gold_label = "Entailment"

print("\n===== EVALUATION =====")

print("Gold answer:", gold_label)
print("Predicted answer:", answer.label)
print("Correct prediction:", answer.label == gold_label)
