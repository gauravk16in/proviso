import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

path = ROOT / "data/contract-nli/train.json"

with open(path, encoding="utf-8") as f:
    data = json.load(f)

documents = data["documents"]
labels = data["labels"]

print("\n===== DATASET OVERVIEW =====")
print("Total contracts:", len(documents))
print("Total hypotheses:", len(labels))

document = documents[0]

print("\n===== FIRST CONTRACT =====")
print("Document ID:", document["id"])
print("File name:", document["file_name"])
print("Characters:", len(document["text"]))
print("Total spans:", len(document["spans"]))

print("\n===== CONTRACT PREVIEW =====")
print(document["text"][:500])

print("\n===== FIRST 5 SPANS =====")

for i, (start, end) in enumerate(document["spans"][:5]):

    span_text = document["text"][start:end]

    print(f"\nSpan {i} | Characters {start}-{end}")
    print(span_text)
    
annotations = document["annotation_sets"][0]["annotations"]

# Select a hypothesis that has supporting evidence
key = next(
    key for key, value in annotations.items()
    if value["spans"]
)

annotation = annotations[key]

print("\n===== GOLD ANSWER =====")

print("Hypothesis:", labels[key]["hypothesis"])
print("Correct answer:", annotation["choice"])
print("Evidence IDs:", annotation["spans"])

print("\n===== GOLD EVIDENCE =====")

for span_id in annotation["spans"]:
    start, end = document["spans"][span_id]

    print(f"\nSpan {span_id}:")
    print(document["text"][start:end])