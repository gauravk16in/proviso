"""Local, extractive review of one immutable uploaded agreement revision."""
from collections import Counter
from dataclasses import dataclass
import re

from experiments.legal_edges_v2 import REFERENCE, extract_edges

PROMPTS = [
    "When may confidential information be disclosed?",
    "Do confidentiality obligations survive termination?",
    "What is excluded from confidential information?",
]
DISCLOSURE = re.compile(r"\b(?:disclos(?:e[sd]?|ing|ures?)|shar(?:e|ed|ing)|reveal\w*|divulg\w*|divulge|mak(?:e|es|ing) available)\b", re.I)
DURATION = re.compile(r"\b(?:surviv\w*|terminat\w*|expir\w*|how long|duration|after (?:it |the agreement )?ends?|(?:\d+|one|two|three|four|five|ten)\s+(?:days|months|years))\b", re.I)
SURVIVAL = re.compile(
    r"\b(?:surviv\w*|(?:confidentiality|non.disclosure) (?:dut\w+|obligations?)?.{0,45}"
    r"(?:continues?|remains?|expires?|lasts?|ends?|ceases?))\b", re.I,
)
DISCLOSER = re.compile(r"\bdisclosing (?:party|person|entity)\b", re.I)
RETURN = re.compile(r"\b(?:return\w*|destroy\w*|destruct\w*|delet\w*|retain\w*|retention)\b", re.I)
CONFIDENTIAL_QUESTION = re.compile(r"^\s*(?:is|are|would)\b.*\bconfidential(?: information)?\s*\??$", re.I)
PAYMENT_QUESTION = re.compile(r"\b(?:payment|invoice|fee)s?\b", re.I)
NO_PAYMENT = re.compile(r"\b(?:contains? no payment obligations?|(?:does|do) not (?:create|impose) (?:any )?payment obligations?)\b", re.I)
DEFINITION = re.compile(r"\b(?:defin\w*|exclu\w*|counts as|qualifies as|does not include|what (?:is|constitutes) confidential)\b", re.I)
USE = re.compile(r"\b(?:us(?:e|es|ed|ing)|purpose|utiliz\w*)\b", re.I)
CONFIDENTIAL = re.compile(r"\b(?:confidential\w*|non.disclosure|proprietary|protected information|secrecy)\b", re.I)
QUALIFICATION = re.compile(
    r"\b(?:except\w*|unless|subject to|provided (?:that|however)|notwithstanding|only if|only to the extent|"
    r"to the extent (?:required|permitted)|does not (?:include|apply)|shall not (?:include|apply)|"
    r"(?:may|permitted to)\s+(?:disclos\w*|shar\w*|retain\w*|us[eo]\w*)|"
    r"permitted disclos\w*|prior written consent|compelled disclosure|without (?:consent|permission|authorization)|in the event of|carve.outs?)\b", re.I,
)
EXCLUSIONS = re.compile(
    r"\b(?:public(?:ly (?:available|known|accessible)| domain| knowledge)|independently develop\w*|"
    r"prior (?:knowledge|possession)|already (?:known|in (?:its|the recipient.s) possession)|"
    r"(?:do|does|shall) not (?:include|apply)|exclu\w*)\b", re.I,
)
RESTRICTION = re.compile(
    r"\b(?:shall|must|may not|agrees? to|will|undertakes? to|prohibit\w*|may only|only (?:for|to|if)|"
    r"obligations? (?:remain|continue|survive)|(?:continues?|survives?|remains?))\b", re.I,
)
DISCLOSURE_RULE = re.compile(
    r"\b(?:(?:keep|hold|maintain)\s+(?:the\s+)?(?:[\w’\-]+\s+){0,4}(?:confidential|in confidence)|not\s+(?:otherwise\s+)?(?:disclos\w*|shar\w*|divulg\w*|reveal\w*|make available)|"
    r"prohibit\w*\s+(?:(?:from|the)\s+)?disclos\w*|"
    r"(?:only|solely)\s+(?:disclos\w*|shar\w*)|"
    r"(?:disclosure|sharing)\s+(?:is|shall be|must be)\s+(?:limited|prohibited|restricted))\b", re.I,
)
PERMISSION = re.compile(
    r"\b(?:(?:may|permitted to|is allowed to)\s+(?:disclos\w*|shar\w*)|"
    r"disclosure\s+(?:may be made|is permitted|is allowed))\b", re.I,
)
COMPULSION = re.compile(
    r"\b(?:subpoena|court order|judicial process|regulatory (?:request|demand|order)|"
    r"government(?:al)? (?:order|demand)|compel\w*|compulsory disclosure|required by (?:applicable )?(?:law|regulation)|"
    r"required (?:by|under) (?:a |an |the )?(?:statute|order))\b", re.I,
)
NOTICE = re.compile(r"\b(?:notify|notif(?:ied|ication)|(?:give|provide|send|deliver)\s+(?:\w+\s+){0,7}notice|written notice)\b", re.I)
PROTECTION = re.compile(
    r"\b(?:protective order|confidential treatment|reasonabl\w* practicable|"
    r"to the extent (?:not prohibited|permitted)|(?:if|when|where) (?:lawfully|legally) (?:possible|permitted)|"
    r"minimum (?:portion|amount)|only (?:that|the) portion)\b", re.I,
)
SPECIFIC_RECIPIENT = re.compile(r"\b(?:advis[eo]rs?|consultants?|contractors?|representatives?|personnel|employees?|agents?|auditors?)\b", re.I)
RECIPIENT_CLASS = re.compile(rf"(?:{SPECIFIC_RECIPIENT.pattern}|\bthird part(?:y|ies)\b)", re.I)
RECIPIENT_DEF = re.compile(
    r"^\s*(?P<term>[“\"‘']?[A-Za-z][A-Za-z -]{1,45}[”\"’']?)\s*(?::|\b(?:means|refers to|is defined as)\b)",
    re.I,
)
NOTICE_BRIDGE = re.compile(
    r"^(?:in (?:that|such) (?:case|event)|(?:the|such|that) (?:notice|notification)|"
    r"before (?:doing so|disclosure)|promptly (?:give|notify)|(?:it|they|the recipient|the receiving party) must)\b", re.I,
)
DEFINES = re.compile(r"\b(?:shall mean|means|is defined as|is understood to mean|refers to)\b", re.I)
HEADING = re.compile(r"^(?:#{1,6}\s+)?(?:(?:section|clause|article|paragraph)\s+|§\s*)?(\d{1,3}(?:\.\d{1,3})*)(?:[.):–-](?:\s+|$)|\s+)", re.I)
LIST_ITEM = re.compile(r"^(?:\([A-Za-z0-9ivxIVX]+\)|[-•*]|[a-z]\))\s+")
CONTINUATION = re.compile(r"^[a-z]|^(?:Except|Unless|Subject to|Provided that|Notwithstanding)\b")
TOPIC_TITLE = re.compile(
    r"^(?:(?:duty|duties|obligations?|limitations?|use|scope|term|duration|exceptions?|"
    r"exclusions?|definitions?|survival|disclosure|confidential\w*|permitted|required|return|"
    r"destruction|retention|termination|protection|and|of|the|information|compelled|non.disclosure)\s*)+[.:]?$", re.I,
)
FOLLOW_UP = re.compile(r"^\s*(?:they\b|assume\b|but we\b|and\b|what (?:if|about|are the exceptions)\b|which exceptions\b|how about\b|does that\b|are there\b|any\b)", re.I)
OTHER_TASK = re.compile(r"\b(?:enforceab\w*|sue|damages|penalt\w*|(?:what|which) jurisdiction|should i sign|who wins)\b", re.I)
SECTION_SYMBOL = re.compile(r"§\s*(\d{1,3}(?:\.\d{1,3})*)")
CONDITIONAL_REFERENCE = re.compile(
    r"\b(?:subject to|except (?:as (?:allowed|provided|permitted) (?:by|under)|under)|unless provided in|only (?:when|if) every condition in)"
    r"\s+(?:(?:section|clause|article|paragraph)\s+|§\s*)(\d{1,3}(?:\.\d{1,3})*)", re.I,
)
MISSING_RECORD = re.compile(
    r"\b(?:subject to|except (?:as|under|in)|unless (?:required by|specified in)|as (?:set out|specified) in)"
    r"\s+(?:the\s+)?((?:schedule|annex|appendix|exhibit|addendum)\s+[\w-]+)", re.I,
)
COVER_FIELD = re.compile(r'<span class="coverpage_link">([^<]+)</span>', re.I)
STOP = set("""a an the and or but if what when where would can could should is are be was were it in to of on at for i we
our my by do does will this that from as any under about how after have has had may me then apply applies nda agreement
confidential confidentiality obligation obligations information recipient receiving disclosing clause section contract
whatsoever which who with their its your there terms""".split())
LABELS = {"notice": "compulsory-disclosure notice", "disclosure": "disclosure", "survival": "survival of confidentiality", "definition": "confidential information",
          "return": "return, destruction or retention", "use": "permitted use", "payment": "payment"}


@dataclass(frozen=True)
class Clause:
    number: str | None
    spans: tuple[dict, ...]

    @property
    def text(self):
        return " ".join(span["text"].strip() for span in self.spans)

    @property
    def structure_text(self):
        # Preserve an explicit heading for the existing relationship extractor.
        if self.number:
            return self.number + ". " + SECTION_SYMBOL.sub(r"Section \1", HEADING.sub("", self.text, count=1))
        return SECTION_SYMBOL.sub(r"Section \1", self.text)


def clauses(pages):
    groups = []
    for page in pages:
        for span in page["spans"]:
            text = span["text"].strip()
            if not text:
                continue
            heading = HEADING.match(text)
            number = heading[1] if heading else None
            item = {**span, "page": page["number"], "key": f"p{page['number']}s{span['id']}"}
            if groups and not heading and not TOPIC_TITLE.fullmatch(text.removeprefix("#").strip()):
                prior = groups[-1][1][-1]
                previous = prior["text"].rstrip()
                heading_text = HEADING.sub("", previous).strip("#* .")
                previous_heading = not heading_text or TOPIC_TITLE.fullmatch(heading_text) or (
                    re.match(r"^(?:#{1,6}\s+)?§", previous) and HEADING.match(previous)
                    and len(heading_text.split()) <= 8 and not RESTRICTION.search(heading_text)
                    and not previous.endswith((".", "!", "?", ";"))
                )
                split_line = prior["page"] == page["number"] and prior["end"] == span["start"]
                # PDF extraction can add a space before a soft line break, even
                # when the next line starts with an acronym or a defined term.
                soft_wrap = (
                    prior["page"] == page["number"] and span["start"] == prior["end"] + 1
                    and prior["text"].endswith(" ") and not previous.endswith((".", "!", "?"))
                )
                wraps = not previous.endswith((".", "!", "?", ";", ":")) and text[:1].islower()
                if (split_line or soft_wrap or LIST_ITEM.match(text) or previous_heading or wraps
                        or (CONTINUATION.match(text) and not previous.endswith((".", "!", "?")))):
                    groups[-1][1].append(item)
                    continue
            groups.append((number, [item]))
    return [Clause(number, tuple(spans)) for number, spans in groups]


def topic_for(question):
    if COMPULSION.search(question) and (NOTICE.search(question) or DISCLOSURE.search(question)):
        return "notice"
    if RETURN.search(question):
        return "return"
    if PAYMENT_QUESTION.search(question) and not DISCLOSURE.search(question):
        return "payment"
    if DURATION.search(question) and not DISCLOSURE.search(question):
        return "survival"
    if (DEFINITION.search(question) or CONFIDENTIAL_QUESTION.search(question)) and not DISCLOSURE.search(question):
        return "definition"
    if DISCLOSURE.search(question) or re.search(r"\b(?:consultants?|advis[oe]rs?|third part(?:y|ies)|subpoena)\b", question, re.I):
        return "disclosure"
    if USE.search(question):
        return "use"
    if CONFIDENTIAL.search(question):
        return "disclosure"
    return None


def words(text):
    return {word for word in re.findall(r"[a-z0-9]+", text.casefold()) if word not in STOP and len(word) > 2}


def rule_strength(text, topic):
    if topic == 'notice':
        if NOTICE.search(text):
            return 5 if COMPULSION.search(text) else 2
        return 0
    restricted = bool(RESTRICTION.search(text))
    if topic == "disclosure":
        action = DISCLOSER.sub("", text)
        if DISCLOSURE_RULE.search(action):
            return 3 if CONFIDENTIAL.search(text) else 2
        return 0
    if topic == "survival":
        return 3 if SURVIVAL.search(text) and CONFIDENTIAL.search(text) else 0
    if topic == "payment":
        return 3 if NO_PAYMENT.search(text) else 0
    if topic == "definition":
        return 3 if CONFIDENTIAL.search(text) and (
            DEFINES.search(text) or re.search(r"\bconfidential information\s+includes?\b", text, re.I) or re.search(r'\(["“]\**confidential information\**["”]\)', text, re.I)
        ) else 0
    if topic == "return":
        return 3 if RETURN.search(text) and restricted else 0
    if topic == "use":
        return 3 if USE.search(text) and restricted and CONFIDENTIAL.search(text) and re.search(
            r"\b(?:only|solely|purpose|may not use|shall not use|must not use|permitted use)\b", text, re.I,
        ) else 0
    return 0


def qualifies(text, topic):
    # Keep the qualifier and its subject close. Consent to assignment should
    # not be retrieved as a disclosure exception from the same long clause.
    heading = HEADING.sub("", text).lstrip("#* ")
    exclusions_heading = bool(re.match(r"^(?:exceptions?|exclusions?)(?:\*+|[.:]|$)", heading, re.I))
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
        if not (QUALIFICATION.search(sentence) or EXCLUSIONS.search(sentence) or PERMISSION.search(sentence)):
            continue
        confidential = bool(CONFIDENTIAL.search(sentence)) or exclusions_heading
        excluded = bool(EXCLUSIONS.search(sentence))
        if topic == "disclosure" and (DISCLOSURE.search(DISCLOSER.sub("", sentence)) or (confidential and excluded)):
            return True
        if topic == "survival" and confidential and (SURVIVAL.search(sentence) or excluded):
            return True
        if topic == "definition" and confidential and excluded:
            return True
        if topic == "return" and RETURN.search(sentence):
            return True
        if topic == "use" and USE.search(sentence) and confidential:
            return True
    return False



def recipient_relationships(passages, texts):
    """Bind cited defined recipient classes to their scope and enumerated members."""
    definitions = {}
    for i, clause in enumerate(passages):
        plain = HEADING.sub("", clause.text, count=1).lstrip("#* ")
        match = RECIPIENT_DEF.match(plain)
        if match:
            term = match["term"].strip(" “\"‘’”'").casefold()
            if RECIPIENT_CLASS.search(term) or RECIPIENT_CLASS.search(plain[match.end():]):
                definitions.setdefault(term, []).append(i)
    return [
        (i, "USES_RECIPIENT_DEFINITION", target)
        for term, ids in definitions.items()
        for target in ids
        for i, line in enumerate(texts)
        if i not in ids and re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", line, re.I)
        and (DISCLOSURE.search(line) or DISCLOSURE_RULE.search(line) or NOTICE.search(line))
    ]


def notice_relationships(passages, texts):
    edges = []
    for i, text in enumerate(texts):
        if not NOTICE.search(text):
            continue
        for offset in (-1, 1):
            j = i + offset
            if not 0 <= j < len(texts):
                continue
            other = texts[j]
            same_section = bool(passages[i].number and passages[j].number
                                and passages[i].number.split(".")[0] == passages[j].number.split(".")[0])
            if j < i and COMPULSION.search(other) and (passages[i].number is None or same_section):
                edges.append((i, "NOTICE_QUALIFIER", j))
            elif j > i and PROTECTION.search(other) and (same_section or NOTICE_BRIDGE.match(other)):
                edges.append((i, "NOTICE_QUALIFIER", j))
    return edges


def review(pages, question, previous_question="", *, include_links=False):
    passages = clauses(pages)
    references = set(REFERENCE.findall(question) + SECTION_SYMBOL.findall(question))
    topic = topic_for(question)
    if not topic and not references and FOLLOW_UP.match(question):
        topic = topic_for(previous_question)
    if not references and (not topic or OTHER_TASK.search(question)):
        return {
            "summary": "Ask about confidentiality, disclosure, duration, use, return or destruction, or name a clause number.",
            "groups": [], "limitations": [],
        }

    texts = [clause.text for clause in passages]
    query = words(question)
    scores = [len(query & words(text)) for text in texts]
    counts = Counter(clause.number for clause in passages if clause.number)
    exact = [index for index, clause in enumerate(passages) if clause.number in references]
    notice_edges = notice_relationships(passages, texts) if topic == "notice" else []
    linked_notice = {source for source, _, target in notice_edges if COMPULSION.search(texts[target])}
    topics = [topic] if topic else []
    if topic == "disclosure" and DURATION.search(question):
        topics.append("survival")
    governing = list(exact)
    uncovered = []
    remaining_rules = False
    if not references:
        for selected_topic in topics:
            ranked = sorted(
                ((4 if selected_topic == "notice" and i in linked_notice else rule_strength(text, selected_topic),
                  scores[i], i) for i, text in enumerate(texts)),
                key=lambda item: (-item[0], -item[1], item[2]),
            )
            if selected_topic == "notice":
                # Ordinary contractual notices (termination, renewal, address changes) do not establish a compelled-disclosure duty.
                ranked = [item for item in ranked if item[0] >= 4]
            matches = [i for strength, _, i in ranked if strength]
            limit = 2 if len(topics) > 1 else 3
            governing.extend(matches[:limit])
            remaining_rules |= len(matches) > limit
            if not matches:
                uncovered.append(LABELS[selected_topic])
    graph = extract_edges([clause.structure_text for clause in passages])
    if topic in {"disclosure", "notice", "definition"}:
        graph.extend(recipient_relationships(passages, texts))
    graph.extend(notice_edges)
    chosen = dict.fromkeys(governing, "Requested clause" if references else "Governing wording")
    if not references:
        for i in chosen:
            if QUALIFICATION.search(texts[i]):
                chosen[i] = "Governing wording with a qualification"
    direct = set(chosen)
    definitions = set()
    material = set()
    linked = set()
    # Follow explicit rule-to-reference chains. Only conditional or structural reverse
    # links are pulled in so an incidental cross-reference doesn't become an exception.
    for _ in range(3):
        additions = set()
        for left, relation, right in graph:
            if relation in {"USES_DEFINITION", "USES_RECIPIENT_DEFINITION"} and left in direct:
                definitions.add(right)
                if relation == "USES_RECIPIENT_DEFINITION":
                    material.add(right)
            elif relation == "NOTICE_QUALIFIER" and left in direct:
                additions.add(right)
                material.add(right)
            elif relation in {"REFERENCES", "HAS_SUBCLAUSE", "HAS_LIST_ITEM"} and left in direct:
                additions.add(right)
            elif relation == "REFERENCES" and right in direct and QUALIFICATION.search(texts[left]):
                additions.add(left)
        additions -= direct
        linked.update(additions)
        if not additions:
            break
        direct.update(additions)

    condition_targets = {number for i in direct for number in CONDITIONAL_REFERENCE.findall(passages[i].structure_text)}
    qualifiers = {
        i for i, text in enumerate(texts) if any(qualifies(text, candidate_topic) for candidate_topic in topics)
    }
    recipients = {word.casefold().rstrip("s") for word in SPECIFIC_RECIPIENT.findall(question)}
    if topic == "disclosure" and recipients and not COMPULSION.search(question) and not EXCLUSIONS.search(question):
        if any(recipients & {word.casefold().rstrip("s") for word in SPECIFIC_RECIPIENT.findall(texts[i])}
               for i in governing):
            # Keep linked provisions and restrictions. A standalone court-order
            # exception or definition exclusion answers a different question.
            qualifiers = {
                i for i in qualifiers
                if SPECIFIC_RECIPIENT.search(texts[i])
                or DISCLOSURE_RULE.search(DISCLOSER.sub("", texts[i]))
                or not (COMPULSION.search(texts[i]) or (EXCLUSIONS.search(texts[i]) and not PERMISSION.search(texts[i])))
            }
    candidates = linked | definitions | qualifiers
    for left, relation, right in graph:
        if relation == "USES_RECIPIENT_DEFINITION" and left in candidates:
            definitions.add(right)
            material.add(right)
    candidates.update(definitions)
    for i in sorted(candidates - chosen.keys(), key=lambda i: (i not in linked, i not in definitions, -scores[i], i)):
        if (i in material and i not in definitions
                or any(qualifies(texts[i], candidate_topic) for candidate_topic in topics)
                or (i in linked and (QUALIFICATION.search(texts[i]) or passages[i].number in condition_targets))):
            label = "Condition or exception"
        elif i in definitions:
            label = "Referenced definition"
        else:
            label = "Related provision"
        chosen[i] = label

    groups = []
    displayed = set()
    truncated = remaining_rules
    budget = 18
    if material and governing:
        priorities = [governing[0], *(i for i in chosen if i in material)]
        priorities.extend(i for i in chosen if i not in priorities)
    else:
        priorities = list(chosen)
    for i in priorities:
        label = chosen[i]
        clause = passages[i]
        if budget < len(clause.spans) or len(groups) >= 10:
            truncated = True
            continue
        budget -= len(clause.spans)
        displayed.add(i)
        groups.append({
            "label": label,
            "section": clause.number,
            "passages": list(clause.spans),
        })

    limitations = []
    missing = sorted(references - {passages[i].number for i in exact}, key=str)
    for i in chosen:
        for number in REFERENCE.findall(passages[i].structure_text):
            if not counts[number] and number not in missing:
                missing.append(number)
        for match in MISSING_RECORD.findall(texts[i]):
            if not any(re.match(r"^(?:#+\s*)?" + re.escape(match) + r"\b", text, re.I) for text in texts):
                if match not in missing:
                    missing.append(match)
    cover_fields = sorted({field for i in chosen for field in COVER_FIELD.findall(texts[i])})
    if cover_fields and not any(re.match(r"^#+\s+cover page\b", text, re.I) for text in texts):
        limitations.append("Check the cover page for " + ", ".join(cover_fields) + ". Those values are not shown in these passages.")
    if missing:
        labels = [("§" + item if item[0].isdigit() else item) for item in missing[:6]]
        limitations.append("Unresolved references in this revision include " + ", ".join(labels) + ". Check those provisions before relying on the result.")
    if any(counts[number] > 1 for number in references | {number for i in chosen for number in REFERENCE.findall(passages[i].structure_text)}):
        limitations.append("A referenced clause number appears more than once. Check which provision applies.")
    if governing and uncovered:
        limitations.append("I couldn’t identify governing wording about " + " and ".join(uncovered) + " in this revision.")
    if truncated:
        limitations.append("Additional or lengthy provisions were found. Narrow the question or open the document for the full wording.")
    if any(not page["spans"] for page in pages):
        limitations.append("Some pages have no selectable text. They may contain provisions this review could not check.")
    if governing and topic == "payment" and not references:
        summary = "The cited wording states that the agreement contains no payment obligations."
    elif not governing:
        summary = "I couldn’t identify a governing provision for this question in the selected revision."
    elif references:
        summary = "Here is the requested wording and the related provisions I found."
    else:
        summary = "The selected revision contains the following wording on " + " and ".join(LABELS[item] for item in topics) + ". Check the conditions and exceptions below before applying it."
    if governing and topic in {"disclosure", "notice", "definition", "return", "use"} and not any(group["label"] in {"Condition or exception", "Governing wording with a qualification"} for group in groups):
        limitations.append("I didn’t identify a separate condition or exception for this question. Check the governing wording for qualifications within the clause.")
    result = {"summary": summary, "groups": groups, "limitations": limitations}
    if include_links:
        links = [
            {"from": passages[left].number, "relation": relation, "to": passages[right].number}
            for left, relation, right in graph if left in displayed and right in displayed and left != right
            and passages[left].number and passages[right].number
        ]
        if links:
            result["links"] = links[:20]
    return result
