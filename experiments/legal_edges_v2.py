
import re
from collections import defaultdict


LIST = re.compile(r"^\([a-zA-Z0-9]+\)\s*")

HEADING = re.compile(
    r"^\s*(?:(section|clause|article|paragraph)\s+)?"
    r"(\d{1,2}(?:\.\d{1,3})*)([.):\-])?(?=\s|$)",
    re.IGNORECASE
)

REFERENCE = re.compile(
    r"\b(?:section|clause|article|paragraph)\s+"
    r"(\d{1,2}(?:\.\d{1,3})*)\b",
    re.IGNORECASE
)

DEFINITION = re.compile(
    r'["“]([^"”\n]{2,80})["”]\s+'
    r'(?:shall\s+mean|means|refers\s+to|is\s+defined\s+as)\b',
    re.IGNORECASE
)


def extract_edges(spans):

    edges = set()

    def add(source, relation, target):
        if source != target:
            edges.add((source, relation, target))

    # 1. List relationships
    parent = None

    for i, span in enumerate(spans):

        text = span.strip()

        if LIST.match(text):

            if parent is not None:
                add(parent, "HAS_LIST_ITEM", i)

        elif text.endswith(":"):
            parent = i

        else:
            parent = None

    # 2. Identify numbered clauses
    headings = defaultdict(list)

    for i, span in enumerate(spans):

        match = HEADING.match(span.strip())

        if not match:
            continue

        prefix, number, marker = match.groups()

        if not prefix and not marker and "." not in number:
            continue

        headings[number].append(i)

    # Ignore ambiguous duplicate section numbers
    unique = {
        number: ids[0]
        for number, ids in headings.items()
        if len(ids) == 1
    }

    # 3. Hierarchical relationships
    for number, child in unique.items():

        ancestor = number

        while "." in ancestor:

            ancestor = ancestor.rsplit(".", 1)[0]

            if ancestor in unique:

                add(
                    unique[ancestor],
                    "HAS_SUBCLAUSE",
                    child
                )

                break

    # 4. Explicit cross-references
    for i, span in enumerate(spans):

        for match in REFERENCE.finditer(span):

            number = match.group(1)

            if number in unique:

                add(i, "REFERENCES", unique[number])

    # 5. Identify defined terms
    definitions = defaultdict(set)

    for i, span in enumerate(spans):

        for match in DEFINITION.finditer(span):

            term = match.group(1).strip().casefold()

            definitions[term].add(i)

    # 6. Connect term usages to definitions
    for term, targets in definitions.items():

        if len(targets) != 1:
            continue

        target = next(iter(targets))

        pattern = re.compile(
            r"(?<!\w)" + re.escape(term) + r"(?!\w)",
            re.IGNORECASE
        )

        for i, span in enumerate(spans):

            if pattern.search(span):

                add(i, "USES_DEFINITION", target)

    return sorted(edges)
