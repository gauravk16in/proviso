
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

with open(ROOT / "data/contract-nli/train.json") as f:
    data = json.load(f)

document = data["documents"][0]

spans = [
    document["text"][start:end]
    for start, end in document["spans"]
]

print("===== LEGAL STRUCTURE EXTRACTION =====")
print("Document:", document["id"])
print("Total spans:", len(spans))

# Detect list markers: (a), (b), (i), (ii)
list_pattern = re.compile(r"^\([a-zA-Z0-9]+\)\s*")

relations = []
parent = None

# Extract relationships
for i, span in enumerate(spans):
    text = span.strip()

    if list_pattern.match(text):
        if parent is not None:
            relations.append(
                (parent, "HAS_LIST_ITEM", i)
            )

    elif text.endswith(":"):
        parent = i

    else:
        parent = None

# Display relationships
print("\n===== EXTRACTED RELATIONSHIPS =====")

for source, relation, target in relations:
    print(f"Span {source} --[{relation}]--> Span {target}")

# Display summary
print("\n===== SUMMARY =====")
print("Nodes:", len(spans))
print("Relationships:", len(relations))
