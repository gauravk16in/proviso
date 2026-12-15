"""Immutable local review records, a correction history, and portable HTML reports."""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
from typing import Literal
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA = """
CREATE TABLE IF NOT EXISTS private_reviews (
    id TEXT PRIMARY KEY,
    matter_id TEXT NOT NULL REFERENCES matters(id),
    snapshot TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS private_reviews_matter ON private_reviews(matter_id, created_at);
CREATE TABLE IF NOT EXISTS pending_chat_reviews (
    id TEXT NOT NULL, owner TEXT NOT NULL, matter_id TEXT NOT NULL REFERENCES matters(id),
    evidence_id TEXT NOT NULL, snapshot TEXT NOT NULL, expires INTEGER NOT NULL,
    PRIMARY KEY (id, owner)
);
CREATE TABLE IF NOT EXISTS private_review_events (
    review_id TEXT NOT NULL REFERENCES private_reviews(id),
    finding INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    disposition TEXT NOT NULL,
    note TEXT NOT NULL,
    citations TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    PRIMARY KEY (review_id, finding, revision)
);
"""

LABELS = {"accept": "Confirmed", "correct": "Corrected", "reject": "Rejected"}


class ReviewChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: int = Field(ge=0, strict=True)
    disposition: Literal["accept", "correct", "reject"]
    note: str = Field(default="", max_length=2000)
    citations: list[int] = Field(default_factory=list, max_length=800)

    @model_validator(mode="after")
    def validate_change(self):
        if self.disposition != "accept" and not self.note:
            raise ValueError("Enter the correction or the reason for rejection.")
        if len(set(self.citations)) != len(self.citations):
            raise ValueError("Each citation can be selected once.")
        return self


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(snapshot):
    return json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(snapshot):
    return sha256(encode(snapshot).encode()).hexdigest()


def source_index(answer):
    """Number each cited document span once and map findings to its citations."""
    sources = {}
    finding_citations = [[]]
    for group in answer["groups"]:
        doc = group.get("document") or answer["document"]
        refs = []
        for passage in group["passages"]:
            key = (doc["id"], doc["revision"], doc["sha256"], passage["key"])
            if key not in sources:
                sources[key] = {"number": len(sources) + 1, "document": doc, "passage": passage}
            refs.append(sources[key]["number"])
        finding_citations.append(refs)
    for item in answer.get("grounded", {}).get("statements", []):
        finding_citations.append(list(dict.fromkeys(
            ref for group_number in item["evidence"] for ref in finding_citations[group_number]
        )))
    return list(sources.values()), finding_citations


def finding_rows(answer):
    yield answer["summary"], "Summary"
    for group in answer["groups"]:
        label = group["label"] + (" §" + group["section"] if group["section"] else "")
        yield " ".join(span["text"] for span in group["passages"]), label
    for item in answer.get("grounded", {}).get("statements", []):
        yield item["text"], "Gemini draft · " + item["kind"]


def report_html(record, base_url, *, chat=False):
    snapshot = record["snapshot"]
    answer = snapshot["answer"]
    markup = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>Proviso review report</title>',
        """<style>
        :root{color-scheme:light;font:15px/1.55 Inter,system-ui,sans-serif;background:#fcfcfb;color:#232528}
        body{max-width:860px;margin:36px auto;padding:0 20px;overflow-wrap:anywhere}
        h1,h2,h3{line-height:1.2} h1{margin:8px 0} h2{margin-top:32px}
        h3{margin:0 0 10px;font-size:1.02rem}
        a{color:#315448} header,article,li{margin-bottom:14px}
        article{background:#fff;border:1px solid #e7e7e5;border-radius:10px;padding:14px 17px}
        blockquote{margin:10px 0;padding-left:12px;border-left:2px solid #315448;white-space:pre-wrap}
        .meta{color:#5f6269} .change{margin:12px 0 0;white-space:pre-wrap}
        @media print{body{margin:0;padding:0}article,blockquote{break-inside:avoid}a{text-decoration:underline}}
        </style></head><body><header><strong>proviso.</strong><h1>Contract review report</h1>""",
        "<p>" + escape(snapshot["question"]) + "</p>",
        '<p class="meta">Saved review ' + escape(record["id"][:12]) + " · Exported " + escape(now()) + "</p>",
    ]
    if snapshot["selection"]["review_on"]:
        markup.append("<p>Review date " + escape(snapshot["selection"]["review_on"]) + "</p>")
    if snapshot["previous_question"]:
        markup.append("<p>Follow-up to “" + escape(snapshot["previous_question"]) + "”</p>")
    markup.append("</header><h2>Document revisions</h2><ul>")
    for title, doc in snapshot["documents"].items():
        markup.append(
            "<li><strong>" + escape(title) + "</strong> · " + escape(doc["title"]) +
            " · Revision " + escape(doc["revision"]) + "<br>SHA-256 <code>" + escape(doc["sha256"]) + "</code></li>"
        )
    markup.append("</ul><h2>Findings and reviewer decisions</h2>")

    def links(refs):
        return " ".join(f'<a href="#source-{n}">[{n}]</a>' for n in refs)

    for i, (text, label) in enumerate(finding_rows(answer)):
        history = [entry for entry in record["history"] if entry["finding"] == i]
        markup.append(f'<article id="finding-{i}"><h3>{escape(label)}</h3>')
        markup.append("<p><strong>Original finding</strong><br>" + escape(text) + " " +
                      links(record["finding_citations"][i]) + "</p>")
        if history:
            latest = history[-1]
            markup.append('<p class="change"><strong>' + LABELS[latest["disposition"]] + "</strong> · " +
                          escape(latest["recorded_at"]) +
                          (" · " + escape(latest["actor"]) if latest.get("actor") else "") + "<br>" + escape(latest["note"]) + " " +
                          links(latest["citations"]) + "</p>")
            if len(history) > 1:
                markup.append("<h4>Earlier decisions</h4><ul>")
                for entry in history[:-1]:
                    markup.append('<li class="change">' + LABELS[entry["disposition"]] + " · " +
                                  escape(entry["recorded_at"]) +
                                  (" · " + escape(entry["actor"]) if entry.get("actor") else "") + "<br>" + escape(entry["note"]) +
                                  " " + links(entry["citations"]) + "</li>")
                markup.append("</ul>")
        else:
            markup.append('<p class="meta">Awaiting review</p>')
        markup.append("</article>")

    if answer["limitations"]:
        markup.append("<h2>Limitations in the original review</h2><ul>")
        markup.extend("<li>" + escape(item) + "</li>" for item in answer["limitations"])
        markup.append("</ul>")

    markup.append("<h2>Exact source passages</h2>")
    if not record["sources"]:
        markup.append("<p>No source passages were identified for this question.</p>")
    for source in record["sources"]:
        n, doc, passage = source["number"], source["document"], source["passage"]
        href = base_url + "?" + urlencode({
            "view": "chat" if chat else "contracts", "matter": snapshot["matter_id"], "document": doc["id"],
            "revision": doc["revision"], "digest": doc["sha256"], "page": passage["page"], "span": passage["id"],
        })
        metadata = f"Revision {doc['revision']} · {'Page' if doc.get('pdf') else 'Text block'} {passage['page']}"
        markup.append(
            f'<article id="source-{n}"><h3>[{n}] {escape(doc["title"])}</h3><p class="meta">{escape(metadata)}</p>'
            f'<blockquote>{escape(passage["text"])}</blockquote>'
            f'<a href="{escape(href, quote=True)}">Open exact source in Proviso</a></article>'
        )
    markup.append('<footer class="meta">Source links require access to the cited document in Proviso.</footer></body></html>')
    return "\n".join(markup)
