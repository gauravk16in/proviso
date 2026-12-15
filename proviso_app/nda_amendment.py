"""Compare one NDA with one user-selected amendment using cited text."""
from collections import Counter
from dataclasses import dataclass
from datetime import date
import re

from .nda_ask import (
    CONFIDENTIAL, DISCLOSURE, HEADING, QUALIFICATION, REFERENCE, SECTION_SYMBOL, Clause, clauses, qualifies,
    review, rule_strength, topic_for, words,
)

SECTION = r"(?:section\s+|clause\s+|article\s+|paragraph\s+|§\s*)(?P<target>\d{1,3}(?:\.\d{1,3})*)\b"
ITEM_NUMBER = re.compile(r"^(?:#{1,6}\s+)?\d+(?:\.\d+)*[.):–-]\s+")
PREFIX = r'^(?:[“"]\s*)?(?:the\s+)?'
PASSIVE = re.compile(
    PREFIX + SECTION + r"\s+(?:of the (?:original )?(?:agreement|nda|mnda)\s+)?"
    r"(?:is|shall be|will be)\s+(?:hereby\s+)?(?P<operation>"
    r"amended and restated(?:\s+in its entirety)?(?:\s+as follows)?|"
    r"deleted and replaced|replaced(?:\s+in its entirety)?|"
    r"amended (?:by adding|to add|to include|to require)|supplemented|deleted|removed|stricken)\b",
    re.I,
)
ACTIVE = re.compile(
    r"^(?:the parties (?:hereby )?agree to\s+)?(?P<operation>delete and replace|replace|delete|add\s+to|supplement)\s+(?:the\s+)?" + SECTION, re.I,
)
OVERRIDE = re.compile(r"^notwithstanding\s+(?:anything (?:to the contrary )?in\s+)?" + SECTION + r"\s*,", re.I)
CHANGE = re.compile(
    r"\b(?:amend(?:s|ed|ment)|modif(?:ies|ied|ication)|supersed\w+|replac\w+|"
    r"delet\w+|supplement\w+|notwithstanding)\b", re.I,
)
OPERATIVE = re.compile(
    r"\b(?:shall|must|may|will|only|required|permitted|prohibited|appl(?:y|ies)|"
    r"is defined|means|expires?|continues?|survives?|does not|no longer)\b", re.I,
)
AMBIGUOUS_EDIT = re.compile(
    r"\b(?:the words?|the phrase|the sentence|the second|the first|the third|the last|"
    r"only the following words|solely as to subsection)\b", re.I,
)
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DATE_TEXT = rf"(?:\d{{4}}-\d{{2}}-\d{{2}}|{MONTH}\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+{MONTH}\s+\d{{4}})"
EFFECTIVE = re.compile(
    r"\b(?:effective(?:\s+date)?(?:\s+of this amendment)?\s*(?:(?:shall be|is)\s+)?"
    r"(?:(?:as of|on|from)\s+|:\s*|\s+)|(?:takes?|shall take) effect (?:on|as of|from)\s+)"
    rf"(?P<date>{DATE_TEXT})\b", re.I,
)
SIGNATURE = re.compile(
    r"\b(?:effective|takes? effect|becomes? effective).{0,100}\b(?:upon|after|when|once|subject to)\b"
    r".{0,60}\b(?:sign\w*|execut\w*|approv\w*|consent|deliver\w*)\b|"
    r"\b(?:upon|after|once|when) (?:the )?(?:last signature|signed by both parties|execution by both parties)\b",
    re.I,
)


@dataclass(frozen=True)
class Edit:
    kind: str
    target: str
    clause: Clause
    passages: tuple[dict, ...]
    reliable: bool


def date_literal(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        month_numbers = "january february march april may june july august september october november december".split()
        parts = value.lower().replace(",", "").split()
        if len(parts) != 3:
            return None
        day, month, year = parts if parts[0].isdigit() else (parts[1], parts[0], parts[2])
        try:
            return date(int(year), month_numbers.index(month) + 1, int(day))
        except ValueError:
            return None


def find_edits(items):
    edits = []
    consumed = set()
    for i, clause in enumerate(items):
        if i in consumed:
            continue
        text = ITEM_NUMBER.sub("", clause.text, count=1).lstrip("# ")
        match = PASSIVE.match(text) or ACTIVE.match(text)
        override = OVERRIDE.match(text) if not match else None
        if not match and not override:
            continue
        marker = match or override
        target = marker["target"]
        operation = match["operation"].lower() if match else "qualifies"
        tail = text[marker.end():].strip()
        kind = (
            "addition" if re.search(r"add|supplement|amended to require|qualifies", operation) else
            "replacement" if re.search(r"replac|restated", operation) else "deletion"
        )
        evidence = clause.spans
        # A replacement can be printed on the next line/page under the old section number.
        if kind != "deletion" and re.fullmatch(
            r"[,.:\s]*(?:(?:with|by)\s+(?:the following|this)|the following|as follows|with|by)?[“”:.,\s]*", tail, re.I,
        ) and i + 1 < len(items):
            following = items[i + 1]
            candidate = HEADING.sub("", following.text, count=1)
            if following.number in (None, target) and OPERATIVE.search(candidate) and not (PASSIVE.match(candidate) or ACTIVE.match(candidate)):
                tail = candidate
                evidence += following.spans
                consumed.add(i + 1)
        extra_targets = {n for n in REFERENCE.findall(tail) + SECTION_SYMBOL.findall(tail) if n != target}
        multiple = bool(re.match(r"^\s*(?:,|and|or|through|to)\s*(?:(?:sections?|clauses?|§)\s+)?\d", tail, re.I))
        limited = bool(AMBIGUOUS_EDIT.search(tail) or multiple)
        conditional_operation = bool(re.match(r"^[\s,;:.]*(?:if|unless|subject to|provided that)\b", tail, re.I))
        has_text = (
            (kind == "deletion" and not extra_targets and not tail.strip(" .;:"))
            or (kind != "deletion" and (
                OPERATIVE.search(tail) or (kind == "addition" and (
                    QUALIFICATION.search(tail) or (operation.endswith("to require") and len(words(tail)) >= 2)
                ))
            ))
        )
        edits.append(Edit(kind, target, clause, evidence, bool(has_text and not limited and not conditional_operation)))
    return edits, consumed


def evidence(label, section, spans, document):
    return {"label": label, "section": section, "passages": list(spans), "document": document}


def same_area(target, selected):
    return any(target == item or target.startswith(item + ".") or item.startswith(target + ".") for item in selected)


def compare(original, amendment, question, previous_question, review_on, amendment_identity):
    result = review(original["pages"], question, previous_question)
    base_clauses = clauses(original["pages"])
    amendment_clauses = clauses(amendment["pages"])
    original_sections = Counter(item.number for item in base_clauses if item.number)
    edits, consumed = find_edits(amendment_clauses)
    selected = {group["section"] for group in result["groups"] if group["section"]}
    selected.update(REFERENCE.findall(question) + SECTION_SYMBOL.findall(question))
    topic = topic_for(question) or topic_for(previous_question)

    def topical(text):
        return bool(rule_strength(text, topic) or qualifies(text, topic) or
                    (topic == "disclosure" and DISCLOSURE.search(text)) or
                    (CONFIDENTIAL.search(text) and words(question) & words(text)))

    relevant = [item for item in edits if same_area(item.target, selected) or topical(
        " ".join(span["text"] for span in item.passages)
    )]
    edit_counts = Counter(item.target for item in edits)
    edit_clauses = {item.clause.spans[0]["key"] for item in edits}
    possible = [
        clause for i, clause in enumerate(amendment_clauses)
        if i not in consumed and clause.spans[0]["key"] not in edit_clauses
        and (topical(clause.text) or (CHANGE.search(clause.text) and same_area_reference(clause.text, selected)))
    ]
    unclear = [
        item for item in relevant if not item.reliable or original_sections[item.target] != 1
        or edit_counts[item.target] != 1
    ]
    confirmed = [item for item in relevant if item not in unclear]
    dates = {}
    signature_clauses = []
    for clause in amendment_clauses:
        if SIGNATURE.search(clause.text):
            signature_clauses.append(clause)
        for match in EFFECTIVE.finditer(clause.text):
            prefix = ITEM_NUMBER.sub("", clause.text[:match.start()], count=1).strip("# .:")
            is_global = not prefix or bool(re.fullmatch(
                r"(?:this (?:\w+ )?amendment(?: (?:is|becomes|shall be|will be|shall become))?|"
                r"(?:this )?amendment (?:\w+ )?(?:is|becomes|shall be|will be)|"
                r"the)", prefix, re.I,
            ))
            if not is_global and not (len(confirmed) == 1 and confirmed[0].clause == clause):
                continue
            value = date_literal(match["date"])
            if value is not None:
                dates[value] = clause

    additions = []
    limitations = []
    if original["digest"] == amendment["digest"]:
        result["summary"] = "Both selections contain identical file bytes. Select a separate amendment to compare."
        return result
    if confirmed:
        targets = sorted({item.target for item in confirmed})
        for target in targets:
            if not any(group["section"] == target for group in result["groups"]):
                clause = next(item for item in base_clauses if item.number == target)
                result["groups"].append(evidence("Original wording", target, clause.spans, None))
        for group in result["groups"]:
            if group["section"] in targets:
                group["label"] = "Original wording"
        labels = {"replacement": "Amendment replaces", "addition": "Amendment adds or qualifies", "deletion": "Amendment deletes"}
        for item in confirmed:
            additions.append(evidence(labels[item.kind], item.target, item.passages, amendment_identity))
        references = ", ".join("§" + item for item in targets)
        if len(dates) == 1 and not signature_clauses:
            effective, clause = next(iter(dates.items()))
            additions.append(evidence("Amendment effective date", None, clause.spans, amendment_identity))
            summary = f"The amendment states that it changes {references} from {effective.isoformat()}."
            if unclear or possible:
                timing = " Other wording may also affect the result. The governing outcome remains open."
            elif review_on and review_on < effective:
                timing = " For the selected date, review the original wording."
            elif review_on:
                timing = " For the selected date, read the amended wording alongside the remaining NDA terms."
            else:
                timing = " Choose a review date to check timing."
            result["summary"] = summary + timing
        else:
            for clause in signature_clauses[:2]:
                additions.append(evidence("Condition on effectiveness", None, clause.spans, amendment_identity))
            if len(dates) > 1:
                for _, clause in sorted(dates.items())[:3]:
                    additions.append(evidence("Possible effective date", None, clause.spans, amendment_identity))
            result["summary"] = f"The amendment text changes {references}. Which wording applies depends on when the change took effect."
            limitations.append("Confirm the effective date and any conditions such as signature before applying the change.")
        if any(item.target not in selected and any(s.startswith(item.target + ".") for s in selected) for item in confirmed):
            limitations.append("The amendment names a parent section. Check whether the change also covers its individually numbered subsections.")
    elif (possible or unclear or not edits or not result["groups"]
          or any(not item.reliable or original_sections[item.target] != 1 for item in edits)
          or any(not page["spans"] for page in amendment["pages"])):
        result["summary"] = "I couldn’t determine from the selected amendment which wording governs this question."
    else:
        result["summary"] = "The amendment changes other identified sections. I didn’t find a change tied to the passages for this question."
        for item in edits[:3]:
            additions.append(evidence("Amendment to another section", item.target, item.passages, amendment_identity))

    if confirmed:
        limitations.append("This comparison follows the selected texts. Confirm that the amendment applies to this NDA and the relevant parties.")
    if unclear or possible:
        limitations.append("The amendment contains wording with an unresolved target, scope or operation. Check it against the original before relying on a change.")
        for item in unclear[:3]:
            additions.append(evidence("Unresolved amendment wording", item.target, item.passages, amendment_identity))
        for clause in possible[:3]:
            additions.append(evidence("Potentially relevant amendment wording", clause.number, clause.spans, amendment_identity))
    if not edits and not possible:
        limitations.append("I couldn’t locate an explicit clause change in the amendment. Check whether the selected file is the applicable amendment.")
    if any(not page["spans"] for page in amendment["pages"]):
        limitations.append("Some amendment pages have no selectable text and were unavailable for comparison.")
    if confirmed and not (unclear or possible) and len(dates) == 1 and not signature_clauses:
        if any(not page["spans"] for page in amendment["pages"]):
            result["summary"] = "The amendment contains explicit changes to the cited wording. Some pages were unavailable for comparison."
    extra_spans = 24
    seen = set()
    for group in additions:
        keys = tuple(span["key"] for span in group["passages"])
        if keys in seen:
            continue
        if len(keys) > extra_spans:
            note = "Additional amendment passages were found. Open the amendment to review the full wording."
            if note not in limitations:
                limitations.append(note)
            continue
        seen.add(keys)
        extra_spans -= len(keys)
        result["groups"].append(group)
    result["limitations"] = limitations + ["Original NDA. " + item for item in result["limitations"]]
    return result


def same_area_reference(text, selected):
    return any(same_area(number, selected) for number in REFERENCE.findall(text) + SECTION_SYMBOL.findall(text))
