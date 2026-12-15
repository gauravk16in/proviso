"""Proviso: frozen test retrieval, sampled Gemini evaluation, and diagnostics.
Place in ~/proviso/experiments/final_benchmark.py. Python 3.10+.
Only sample and diagnostic modes use Gemini. Run one process at a time.
"""
import argparse
import hashlib
import json
import os
import random
import sqlite3
import time
from getpass import getpass
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
MODEL = "gemini-3.5-flash-lite"
K, BUDGET, SAMPLE_SIZE, SEED = 5, 512, 80, 42
GAP_SECONDS = 6.1
RETRY_DELAYS = (8.0, 16.0, 32.0)
RETRYABLE_CODES = {500, 502, 503, 504}
PROMPT = """You are a contract natural language inference system.
Evaluate the hypothesis using only the supplied contract text.
Entailment: the evidence supports the hypothesis.
Contradiction: the evidence contradicts the hypothesis.
NotMentioned: the evidence establishes neither.
Consider all relevant conditions, exceptions and qualifications.
Cite all supplied spans necessary to justify your answer.
Never invent evidence or legal facts.
Keep your explanation concise."""
METHODS = {"sample": ["Vector", "Proviso", "FullContext"],
           "diagnostic": ["Vector", "Proviso"]}


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def save_json(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temp.replace(path)


def load_inputs():
    raw_data = (ROOT / "data/contract-nli/test.json").read_text()
    raw_rows = (RUNS / "test_retrieval.json").read_text()
    data, rows = json.loads(raw_data), json.loads(raw_rows)
    docs = {str(d["id"]): d for d in data["documents"]}
    by_key = {(str(r["document_id"]), r["hypothesis_id"]): r for r in rows}
    expected = {(d, h) for d in docs for h in data["labels"]}
    if set(by_key) != expected or len(rows) != len(expected):
        raise ValueError("Retrieval file is incomplete or has duplicate questions")
    for (doc_id, _), row in by_key.items():
        n = len(docs[doc_id]["spans"])
        if n == 0 or len(row["scores"]) != n:
            raise ValueError(f"Invalid span scores: {doc_id}")
        for name in ("ranking", "graph_ranking"):
            if sorted(row[name]) != list(range(n)):
                raise ValueError(f"Invalid ranking: {doc_id} {name}")
    keys = sorted(by_key)
    sample = random.Random(SEED).sample(keys, min(SAMPLE_SIZE, len(keys)))
    changed = [key for key in keys if set(by_key[key]["ranking"][:K]) !=
               set(by_key[key]["graph_ranking"][:K])]
    manifest = {"seed": SEED, "sample_size": SAMPLE_SIZE, "k": K,
                "evidence_budget": BUDGET, "model": MODEL,
                "dataset_sha256": digest(raw_data),
                "retrieval_sha256": digest(raw_rows),
                "prompt_sha256": digest(PROMPT),
                "sample": [list(k) for k in sample],
                "diagnostic": [list(k) for k in changed]}
    path = RUNS / "test_benchmark_manifest.json"
    if path.exists() and json.loads(path.read_text()) != manifest:
        raise ValueError("Benchmark inputs changed. Preserve the old runs; do not mix experiments.")
    save_json(path, manifest)
    return data, docs, by_key, {"sample": sample, "diagnostic": changed}


def annotation(docs, key):
    return docs[key[0]]["annotation_sets"][0]["annotations"][key[1]]


def recall(ids, gold):
    return len(set(ids) & gold) / len(gold) if gold else None


def retrieve_controls(row):
    ranked, scores = row["ranking"], row["scores"]
    seeds = ranked[:2]
    def fill(candidates):
        return list(dict.fromkeys(i for i in candidates + ranked
                                  if 0 <= i < len(ranked)))[:K]
    adjacent = {i for s in seeds for i in (s - 1, s + 1)
                if 0 <= i < len(ranked) and i not in seeds}
    adjacent = sorted(adjacent, key=lambda i: (-scores[i], i))
    return {"Vector": ranked[:K], "Forward": fill(seeds + [s + 1 for s in seeds]),
            "Neighbors": fill(seeds + adjacent), "Proviso": row["graph_ranking"][:K]}


def score_retrieval(docs, rows):
    metrics = {m: [] for m in ("Vector", "Forward", "Neighbors", "Proviso")}
    no_evidence = improved = worsened = 0
    for key, row in rows.items():
        gold = set(annotation(docs, key)["spans"])
        if not gold:
            no_evidence += 1
            continue
        choices = retrieve_controls(row)
        for m, ids in choices.items():
            metrics[m].append((recall(ids, gold), gold.issubset(ids), len(gold) > 1))
        v, g = recall(choices["Vector"], gold), recall(choices["Proviso"], gold)
        improved += g > v
        worsened += g < v
    summary = {m: {"recall_at_5": mean(x[0] for x in vals),
                   "all_found_at_5": mean(x[1] for x in vals),
                   "multi_span_recall_at_5": mean(x[0] for x in vals if x[2])
                   if any(x[2] for x in vals) else None}
               for m, vals in metrics.items() if vals}
    changed = sum(set(r["ranking"][:K]) != set(r["graph_ranking"][:K]) for r in rows.values())
    vector_ms = [r["vector_search_ms"] for r in rows.values()]
    graph_ms = [r["vector_search_ms"] + r["graph_extra_ms"] for r in rows.values()]
    result = {"questions": len(rows), "with_evidence": len(rows) - no_evidence,
              "without_evidence": no_evidence, "changed": changed,
              "improved": improved, "worsened": worsened, "methods": summary,
              "mean_vector_ms": mean(vector_ms), "mean_proviso_ms": mean(graph_ms)}
    if summary:
        result["gain_pp"] = 100 * (summary["Proviso"]["recall_at_5"] - summary["Vector"]["recall_at_5"])
    save_json(RUNS / "test_retrieval_metrics.json", result)
    print("\n===== OFFICIAL TEST RETRIEVAL =====")
    print(f"Questions: {len(rows)} | With evidence: {len(rows)-no_evidence} | No evidence: {no_evidence}")
    print(f"{'Method':<12} {'Recall@5':>10} {'All found':>10} {'Multi':>10}")
    for m, s in summary.items():
        multi = s['multi_span_recall_at_5']
        print(f"{m:<12} {s['recall_at_5']:>10.2%} {s['all_found_at_5']:>10.2%} " +
              (f"{multi:>10.2%}" if multi is not None else "       N/A"))
    if summary:
        print(f"Proviso vs Vector: {result['gain_pp']:+.2f} pp")
    print(f"Improved: {improved} | Worsened: {worsened} | Changed evidence: {changed}")
    print(f"Mean vector search: {mean(vector_ms):.3f} ms")
    print(f"Mean Proviso search + reranking: {mean(graph_ms):.3f} ms")
    print("Gemini requests: 0 | Saved: runs/test_retrieval_metrics.json")


class RequestCap(Exception):
    pass


class Store:
    def __init__(self):
        self.db = sqlite3.connect(RUNS / "test_answer_cache.sqlite3")
        self.db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, body TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS results (cohort TEXT, doc TEXT, hyp TEXT, method TEXT, body TEXT, PRIMARY KEY(cohort, doc, hyp, method))")
        self.db.commit()

    def cached(self, key):
        row = self.db.execute("SELECT body FROM cache WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO cache VALUES (?,?)", (key, json.dumps(value)))
        self.db.commit()

    def has_result(self, cohort, key, method):
        return self.db.execute("SELECT 1 FROM results WHERE cohort=? AND doc=? AND hyp=? AND method=?", (cohort, *key, method)).fetchone() is not None

    def save_result(self, cohort, key, method, result):
        self.db.execute("INSERT OR REPLACE INTO results VALUES (?,?,?,?,?)", (cohort, *key, method, json.dumps(result)))
        self.db.commit()

    def results(self, cohort):
        return [json.loads(r[0]) for r in self.db.execute("SELECT body FROM results WHERE cohort=? ORDER BY doc,hyp,method", (cohort,))]


class Gemini:
    def __init__(self, store, max_calls):
        from google import genai
        from google.genai import types
        from pydantic import BaseModel
        from typing import Literal

        class LegalAnswer(BaseModel):
            label: Literal["Entailment", "Contradiction", "NotMentioned"]
            evidence_ids: list[int]
            explanation: str

        self.schema = LegalAnswer
        self.store, self.cap = store, max_calls
        self.calls = self.generations = self.counts = self.hits = 0
        self.retries = 0
        self.last = None
        self.client = genai.Client(api_key=os.getenv("GEMINI_API_KEY") or getpass("Gemini API key: "),
                                   http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)))
        self.config = types.GenerateContentConfig(system_instruction=PROMPT,
            temperature=0, max_output_tokens=768,
            thinking_config=types.ThinkingConfig(thinking_level="minimal"),
            response_mime_type="application/json",
            response_json_schema=LegalAnswer.model_json_schema())
        self.config_key = digest(MODEL + self.config.model_dump_json())

    def request(self, kind, fn):
        # SDK retries stay disabled: every attempt is paced and counted here.
        for attempt in range(len(RETRY_DELAYS) + 1):
            if self.calls >= self.cap:
                raise RequestCap(f"Reached this run's cap of {self.cap} API attempts")
            if self.last is not None:
                time.sleep(max(0, GAP_SECONDS - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            self.calls += 1
            self.counts += kind == "count"
            self.generations += kind == "generate"
            self.retries += attempt > 0
            start = time.perf_counter()
            try:
                value = fn()
                return value, time.perf_counter() - start
            except Exception as exc:
                code = getattr(exc, "code", None)
                if code not in RETRYABLE_CODES or attempt == len(RETRY_DELAYS):
                    raise
                if self.calls >= self.cap:
                    raise RequestCap(f"Reached this run's cap of {self.cap} API attempts") from exc
                delay = RETRY_DELAYS[attempt]
                print(f"  Gemini HTTP {code} | {kind} | retry in {delay:g}s "
                      f"({attempt+1}/{len(RETRY_DELAYS)}) | "
                      f"API attempts {self.calls}/{self.cap}", flush=True)
                time.sleep(delay)

    def count(self, context):
        key = "count:" + digest(MODEL + "\n" + context)
        cached = self.store.cached(key)
        if cached is not None:
            self.hits += 1
            return cached
        result, _ = self.request("count", lambda: self.client.models.count_tokens(model=MODEL, contents=context))
        value = result.total_tokens
        if value is None:
            raise ValueError("Gemini returned no token count")
        self.store.put(key, value)
        return value

    def answer(self, hypothesis, context):
        content = f"Hypothesis:\n{hypothesis}\n\nContract evidence:\n{context}"
        key = "answer:" + digest(self.config_key + content)
        cached = self.store.cached(key)
        if cached is not None:
            self.hits += 1
            return cached, True
        response, latency = self.request("generate", lambda: self.client.models.generate_content(
            model=MODEL, contents=content, config=self.config))
        answer = self.schema.model_validate_json(response.text)
        usage = response.usage_metadata
        if usage is None:
            raise ValueError("Gemini returned no usage metadata")
        inp = usage.prompt_token_count or 0
        out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        value = {"label": answer.label, "citations": answer.evidence_ids,
                 "explanation": answer.explanation, "input_tokens": inp, "output_tokens": out,
                 "api_latency_s": latency, "estimated_paid_cost_usd": (inp * .30 + out * 2.50) / 1e6}
        self.store.put(key, value)
        return value, False


def budgeted_context(spans, ranking, gemini):
    selected = list(ranking[:K])
    while selected:
        text = "\n\n".join(f"[Span {i}]\n{spans[i]}" for i in sorted(selected))
        n = gemini.count(text)
        if n <= BUDGET:
            return selected, text, n
        selected.pop()
    return [], "", 0


def full_context(doc):
    text = doc["text"]
    for start, i in sorted(((s, i) for i, (s, _) in enumerate(doc["spans"])), reverse=True):
        text = text[:start] + f"\n[Span {i}]\n" + text[start:]
    return text


def report(store, cohort, keys):
    rows = store.results(cohort)
    expected = set(keys)
    methods = METHODS[cohort]
    groups = {}
    for r in rows:
        key = (r["document_id"], r["hypothesis_id"])
        if key in expected:
            groups.setdefault(key, {})[r["method"]] = r
    paired = [group for group in groups.values() if all(m in group for m in methods)]
    print(f"\n===== {cohort.upper()} ANSWER REPORT =====")
    print(f"Complete paired questions: {len(paired)}/{len(keys)}")
    summary = {"cohort": cohort, "planned_questions": len(keys), "complete_questions": len(paired), "methods": {}}
    for method in methods:
        subset = [g[method] for g in paired]
        if not subset:
            continue
        cr = [r["citation_recall"] for r in subset if r["citation_recall"] is not None]
        er = [r["evidence_recall"] for r in subset if r["evidence_recall"] is not None]
        times = [r["api_latency_s"] for r in subset]
        s = {"accuracy": mean(r["correct"] for r in subset),
             "citation_recall": mean(cr) if cr else None,
             "evidence_recall": mean(er) if er else None,
             "valid_citation_ids": mean(r["valid_citations"] for r in subset),
             "input_tokens": mean(r["input_tokens"] for r in subset),
             "mean_api_latency_s": mean(times), "median_api_latency_s": median(times),
             "estimated_paid_cost_usd_per_question": mean(r["estimated_paid_cost_usd"] for r in subset),
             "mean_search_ms": mean(r["search_ms"] for r in subset)}
        summary["methods"][method] = s
        print(f"\n{method} | Accuracy: {s['accuracy']:.2%}")
        print(f"  Citation recall: {s['citation_recall']:.2%}" if cr else "  Citation recall: N/A")
        print(f"  Evidence recall: {s['evidence_recall']:.2%}" if er else "  Evidence recall: N/A")
        print(f"  Valid citation IDs: {s['valid_citation_ids']:.2%}")
        print(f"  Mean input tokens: {s['input_tokens']:.1f}")
        print(f"  API latency mean/median: {s['mean_api_latency_s']:.2f}s / {s['median_api_latency_s']:.2f}s")
        print(f"  Estimated paid cost/question: ${s['estimated_paid_cost_usd_per_question']:.6f}")
    if paired:
        wins = sum(g["Proviso"]["correct"] and not g["Vector"]["correct"] for g in paired)
        losses = sum(g["Vector"]["correct"] and not g["Proviso"]["correct"] for g in paired)
        changed = sum(set(g["Vector"]["retrieved"]) != set(g["Proviso"]["retrieved"]) for g in paired)
        summary.update(graph_only_correct=wins, vector_only_correct=losses, budgeted_evidence_changed=changed,
                       accuracy_gain_pp=100 * (wins - losses) / len(paired))
        print(f"\nGraph only correct: {wins} | Vector only correct: {losses}")
        print(f"Changed budgeted evidence: {changed}/{len(paired)}")
        print(f"Accuracy gain: {summary['accuracy_gain_pp']:+.2f} pp")
    save_json(RUNS / f"test_answer_{cohort}_report.json", summary)
    save_json(RUNS / f"test_answer_{cohort}_results.json", rows)
    print("Latency measures successful generation attempts only; excludes embedding, token counting, failed attempts, retry backoff and rate-limit waiting. Cache hits reuse original inference timings.")
    print("Costs use standard uncached paid rates, not your actual free-tier bill.")


def run_answers(data, docs, rows, cohorts, cohort, max_calls):
    store = Store()
    keys = cohorts[cohort]
    methods = METHODS[cohort]
    remaining = sum(not store.has_result(cohort, key, m) for key in keys for m in methods)
    print(f"===== {cohort.upper()} ANSWER BENCHMARK =====")
    print(f"Questions: {len(keys)} | Remaining method results: {remaining} | Request cap: {max_calls}")
    if not remaining:
        report(store, cohort, keys)
        return
    gemini = Gemini(store, max_calls)
    try:
        for idx, key in enumerate(keys, 1):
            doc_id, hyp_id = key
            row, doc = rows[key], docs[doc_id]
            hypothesis = data["labels"][hyp_id]["hypothesis"]
            spans = [doc["text"][a:b] for a, b in doc["spans"]]
            gold = None
            # Alternate which retrieval method is requested first to reduce order bias.
            order = list(methods)
            if idx % 2 == 0:
                order[0], order[1] = order[1], order[0]
            for method in order:
                if store.has_result(cohort, key, method):
                    continue
                if method == "FullContext":
                    selected, context, tokens = list(range(len(spans))), full_context(doc), None
                    search_ms = 0
                else:
                    ranking = row["ranking"] if method == "Vector" else row["graph_ranking"]
                    selected, context, tokens = budgeted_context(spans, ranking, gemini)
                    search_ms = row["vector_search_ms"] + (row["graph_extra_ms"] if method == "Proviso" else 0)
                answer, reused = gemini.answer(hypothesis, context)
                # Read gold only after a prediction is returned or loaded from cache.
                gold = annotation(docs, key)
                evidence = set(gold["spans"])
                citations = set(answer["citations"])
                result = {"document_id": doc_id, "hypothesis_id": hyp_id, "method": method,
                          "retrieved": selected, "evidence_tokens": tokens, "search_ms": search_ms,
                          "gold_label": gold["choice"], "gold_spans": sorted(evidence),
                          "correct": answer["label"] == gold["choice"],
                          "valid_citations": citations.issubset(selected),
                          "citation_recall": recall(citations & set(selected), evidence),
                          "evidence_recall": recall(selected, evidence), "cache_hit": reused, **answer}
                store.save_result(cohort, key, method, result)
                print(f"[{idx}/{len(keys)}] Contract {doc_id} | {method:<11} | "
                      f"{'correct' if result['correct'] else 'wrong':<7} | "
                      f"{'cached' if reused else 'live'} | API attempts {gemini.calls}/{max_calls}", flush=True)
    except (RequestCap, KeyboardInterrupt) as exc:
        print(f"\nStopped safely: {exc or 'interrupted'}")
    except Exception as exc:
        # Unretryable errors or exhausted retries: preserve results and resume later.
        print(f"\nStopped on {type(exc).__name__}: {str(exc)[:300]}")
        print("Check quota/network/model access before rerunning. Successful results are saved.")
    finally:
        print(f"\nAPI attempts this run: {gemini.calls} (generation {gemini.generations}, token counts {gemini.counts})")
        print(f"Retried API attempts: {gemini.retries}")
        print(f"Cache hits this run: {gemini.hits}")
        report(store, cohort, keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["retrieval", "sample", "diagnostic", "report"])
    parser.add_argument("--max-calls", type=int, default=0, help="Explicit per-run total API-attempt cap, including token counts")
    args = parser.parse_args()
    if args.mode in METHODS and not 1 <= args.max_calls <= 500:
        parser.error("For API modes provide --max-calls between 1 and 500, based on your remaining quota")
    RUNS.mkdir(exist_ok=True)
    data, docs, rows, cohorts = load_inputs()
    if args.mode == "retrieval":
        score_retrieval(docs, rows)
        print(f"Frozen sample: {len(cohorts['sample'])} random questions (seed {SEED})")
        print(f"Frozen graph diagnostic: {len(cohorts['diagnostic'])} changed questions")
    elif args.mode == "report":
        store = Store()
        for cohort, keys in cohorts.items():
            report(store, cohort, keys)
    else:
        run_answers(data, docs, rows, cohorts, args.mode, args.max_calls)


if __name__ == "__main__":
    main()
