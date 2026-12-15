"""Source-grounded legal graph heuristics. No LLM, labels, or benchmark answers.

Each node is an exact substring of the source. Relationships describe explicit
textual cues or document structure, not independently verified legal conclusions.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass, asdict

VERSION = 'decision-v1'

NUMBER = re.compile(r'^\s*(?:(?:section|clause|article|paragraph)\s+)?(\d{1,2}(?:\.\d{1,3})*)(?:[.):]|(?=\s))\s+', re.I)
REF = re.compile(r'\b(?:sections?|clauses?|articles?|paragraphs?)\s+(\d{1,2}(?:\.\d{1,3})*)\b', re.I)
LIST = re.compile(r'^\s*\([a-z0-9ivx]+\)\s+', re.I)
DEF = re.compile(r'["\u201c]([^"\u201d\n]{2,80})["\u201d]\s+(?:shall\s+mean|means|refers\s+to|is\s+defined\s+as)\b', re.I)
QUALIFIER = re.compile(r'\b(?:provided\s+(?:that|however)|subject\s+to|on\s+condition\s+that|only\s+if|so\s+long\s+as|as\s+long\s+as|unless|except(?:\s+(?:that|as|where|for))?|notwithstanding|if|upon\s+(?:termination|expiration|request))\b', re.I)
EXCEPT = re.compile(r'\b(?:unless|except)\b', re.I)
OVERRIDE = re.compile(r'\bnotwithstanding\b', re.I)
CONDITION = re.compile(r'\b(?:subject\s+to|provided\s+(?:that|however)|only\s+if|on\s+condition\s+that|if|so\s+long\s+as|as\s+long\s+as|upon\s+(?:termination|expiration|request))\b', re.I)
PROHIBIT = re.compile(r'\b(?:shall\s+not|must\s+not|may\s+not|will\s+not|is\s+prohibited|are\s+prohibited|not\s+permitted|not\s+entitled)\b', re.I)
OBLIGE = re.compile(r'\b(?:shall|must|is\s+required\s+to|are\s+required\s+to|agrees\s+to|undertakes\s+to)\b', re.I)
PERMIT = re.compile(r'\b(?:may|is\s+permitted\s+to|are\s+permitted\s+to|is\s+entitled\s+to|has\s+the\s+right\s+to)\b', re.I)

WEIGHTS = {'HAS_CONDITION': 1.0, 'HAS_EXCEPTION': 1.0, 'SUBJECT_TO': 1.0,
           'EXCEPTION_REF': .95, 'OVERRIDES_REFERENCE': .85, 'HAS_OVERRIDE': 1.0, 'REFERENCES': .8,
           'HAS_SUBCLAUSE': .55, 'HAS_LIST_ITEM': .65, 'PART_OF': .6,
           'USES_DEFINITION': .45}
CRITICAL = {'HAS_CONDITION', 'HAS_EXCEPTION', 'SUBJECT_TO', 'EXCEPTION_REF', 'OVERRIDES_REFERENCE', 'HAS_OVERRIDE'}

@dataclass(frozen=True)
class Node:
    key: str
    span_id: int
    role: str
    text: str
    start: int
    end: int

    def public(self):
        return asdict(self)


def role(text):
    if DEF.search(text): return 'Definition'
    # Classify the lead proposition, not a later condition containing a modal.
    first = QUALIFIER.search(text)
    lead = text[:first.start()] if first and first.start() > 0 else text
    # Leading section labels are not a substantive clause. For introductory
    # conditions/override language, classify the following modal instead.
    if not re.search(r'[A-Za-z]{3,}',lead): lead=text
    if PROHIBIT.search(lead): return 'Prohibition'
    if PERMIT.search(lead): return 'Permission'
    if OBLIGE.search(lead): return 'Obligation'
    if EXCEPT.search(lead): return 'Exception'
    if CONDITION.search(lead): return 'Condition'
    return 'Clause'


def qualifier_kind(cue):
    if EXCEPT.search(cue): return 'HAS_EXCEPTION', 'Exception'
    if OVERRIDE.search(cue): return 'HAS_EXCEPTION', 'Override language'
    return 'HAS_CONDITION', 'Condition'


def build_graph(doc):
    """Return nodes + typed edges. The local extraction is used ONLY for indexing;
    retrieval itself must traverse persisted edges in HydraDB."""
    nodes = {}
    edges = set()
    spans = doc.spans
    headings = defaultdict(list)
    definitions = defaultdict(set)
    def add(a, kind, b):
        if a != b and a in nodes and b in nodes: edges.add((a, kind, b))
    for i, (start, end) in enumerate(doc.offsets):
        text = doc.text[start:end]
        key = f's{i}'
        nodes[key] = Node(key, i, role(text), text, start, end)
        m = NUMBER.match(text)
        if m: headings[m.group(1)].append(key)
        for m in DEF.finditer(text): definitions[m.group(1).strip().casefold()].add(key)
        # Each inline qualifier is an exact source substring. Do not interpret
        # it as an independent obligation; the parent clause retains full text.
        matches = list(QUALIFIER.finditer(text))
        for j, m in enumerate(matches):
            a, b = m.start(), matches[j+1].start() if j+1 < len(matches) else len(text)
            if b-a < 8: continue
            k = f's{i}q{j}'
            edge, r = qualifier_kind(m.group())
            nodes[k] = Node(k, i, r, text[a:b], start+a, start+b)
            add(key, edge, k)
    unique = {n: ks[0] for n, ks in headings.items() if len(ks)==1}
    # List introductions and explicit numbering. Reverse edges expose parent context.
    parent = None
    for i, span in enumerate(spans):
        key = f's{i}'
        if LIST.match(span):
            if parent:
                add(parent, 'HAS_LIST_ITEM', key); add(key, 'PART_OF', parent)
                intro = nodes[parent].text
                if re.search(r'\b(?:except|exceptions?)\b[^:]*:\s*$', intro, re.I): add(parent,'HAS_EXCEPTION',key)
                elif re.search(r'\b(?:conditions?|provided|subject\s+to)\b[^:]*:\s*$', intro, re.I): add(parent,'HAS_CONDITION',key)
        elif span.rstrip().endswith(':'): parent = key
        else: parent = None
    for number, key in unique.items():
        ancestor = number
        while '.' in ancestor:
            ancestor = ancestor.rsplit('.',1)[0]
            if ancestor in unique:
                add(unique[ancestor], 'HAS_SUBCLAUSE', key); add(key,'PART_OF',unique[ancestor]); break
    # Explicit cross-references (skip ambiguous duplicate section numbers).
    for key, node in list(nodes.items()):
        for m in REF.finditer(node.text):
            target = unique.get(m.group(1))
            if target is None: continue
            lead = node.text[max(0,m.start()-65):m.start()]
            # Require a cue immediately governing the reference, not an earlier unrelated phrase.
            if re.search(r'\bsubject\s+to\s+(?:the\s+(?:terms|provisions)\s+of\s+)?$',lead,re.I): kind='SUBJECT_TO'
            elif re.search(r'\b(?:except\s+(?:as\s+)?(?:(?:expressly\s+)?(?:provided|permitted|allowed)\s+(?:in|under)\s+)?|unless\s+provided\s+in\s+)$',lead,re.I): kind='EXCEPTION_REF'
            elif re.search(r'\bnotwithstanding\s+(?:the\s+provisions\s+of\s+)?$',lead,re.I): kind='OVERRIDES_REFERENCE'
            else: kind='REFERENCES'
            add(key,kind,target)
            # Explicit notwithstanding clauses must also be discoverable from
            # the clause they qualify. This reverse link preserves the source.
            if kind=='OVERRIDES_REFERENCE' and 'q' not in key:
                add(target,'HAS_OVERRIDE',key)
    for term, targets in definitions.items():
        if len(targets)!=1: continue
        target=next(iter(targets))
        pattern=re.compile(r'(?<!\w)'+re.escape(term)+r'(?!\w)',re.I)
        for i, span in enumerate(spans):
            if pattern.search(span): add(f's{i}','USES_DEFINITION',target)
    return nodes, sorted(edges)


def prefix(doc):
    digest=hashlib.sha256((doc.id+'\x00'+doc.text).encode()).hexdigest()[:24]
    return f'legalclause:{VERSION}-{digest}-'


class SemanticExtractor:
    def __init__(self, doc, nodes, edges):
        self.doc=doc; self.nodes=nodes; self.edges=edges
    async def extract(self, document):
        from selfgraph import Extraction
        if document.text != self.doc.text:
            raise RuntimeError('SelfGraph changed the source text; exact evidence offsets cannot be guaranteed.')
        p=prefix(self.doc)
        return Extraction.model_validate({'entities':[
            {'id':p+n.key,'type':'LegalClause','name':p+n.key,
             'properties':{'document_id':self.doc.id,**n.public(),'version':VERSION}}
            for n in self.nodes.values()], 'relations':[
                {'from_entity':p+a,'type':t,'to_entity':p+b} for a,t,b in self.edges]})
