"""Score frozen snapshots without using Gemini or overwriting original experiments."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

FROZEN_SCRIPT = Path(__file__).resolve().parents[1] / "recovered" / "final_benchmark.py"
INPUTS = ("data/contract-nli/test.json", "runs/test_retrieval.json")
MANIFEST = "test_benchmark_manifest.json"
METRICS = "test_retrieval_metrics.json"
CACHE = "test_answer_cache.sqlite3"

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def invoke(root, mode, *args):
    env = os.environ.copy()
    if mode in {"retrieval", "report"}:
        env.pop("GEMINI_API_KEY", None)
        env.pop("GOOGLE_API_KEY", None)
    subprocess.run([sys.executable, "-u", str(root / "experiments/final_benchmark.py"),
                    mode, *args], cwd=root, check=True, env=env)

def copy_cache(source, target):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)) as src:
        tables = {row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"cache", "results"}.issubset(tables):
            raise ValueError("The saved answer DB lacks evaluator cache/results tables")
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst, pages=128)

def offline(root, require_sample):
    original = root / "runs"
    cache = original / CACHE
    if missing := [name for name in INPUTS if not (root / name).is_file()]:
        raise ValueError("Missing " + ", ".join(missing) + ". Run from the original project; see docs/BENCHMARK.md.")
    if require_sample and not cache.is_file():
        raise ValueError("No saved answer cache; make eval can still score retrieval")
    evaluator = root / "experiments/final_benchmark.py"
    if not evaluator.is_file():
        evaluator = FROZEN_SCRIPT
        print("Using the packaged recovered evaluator (original script not present).", flush=True)
    with tempfile.TemporaryDirectory(prefix="proviso-replay-") as tmp:
        stage = Path(tmp)
        for directory in ("experiments", "data/contract-nli", "runs"):
            (stage / directory).mkdir(parents=True)
        shutil.copyfile(evaluator, stage / "experiments/final_benchmark.py")
        for name in INPUTS:
            shutil.copyfile(root / name, stage / name)
        staged = stage / "runs"
        if (original / MANIFEST).is_file():
            shutil.copyfile(original / MANIFEST, staged / MANIFEST)
        else:
            print("No saved manifest; replay cannot attest the capture’s prior identity.", flush=True)
        invoke(stage, "retrieval")
        if read_json(staged / METRICS).get("questions") != 2091:
            raise ValueError("Expected 2,091 questions from the official test split")
        names = [MANIFEST, METRICS]
        if cache.is_file():
            copy_cache(cache, staged / CACHE)
            invoke(stage, "report")
            for cohort in ("sample", "diagnostic"):
                name = f"test_answer_{cohort}_report.json"
                report = read_json(staged / name)
                complete, planned = report["complete_questions"], report["planned_questions"]
                print(f"{cohort}: {complete}/{planned} paired questions (saved predictions)")
                if cohort == "sample" and require_sample and (planned != 80 or complete != 80):
                    raise ValueError("Expected a complete 80-question paired sample")
                names.append(name)
        else:
            print("No saved answer cache; answer metrics not recomputed.")
        out = Path(tempfile.mkdtemp(prefix="proviso_eval_", dir=original))
        for name in names:
            if name != MANIFEST and (original / name).is_file():
                same = read_json(original / name) == read_json(staged / name)
                print(f"{name}: {'matches' if same else 'differs from'} saved report")
            shutil.copyfile(staged / name, out / name)
        print(f"Offline reports saved to {out}; originals unchanged. No Gemini calls.")

def live(root, mode):
    if os.environ.get("PROVISO_LIVE") != "1" or os.environ.get("PROVISO_FREE_TIER_CONFIRMED") != "1":
        raise ValueError("Live disabled. Verify remaining free quota, then set LIVE=1 FREE_TIER_CONFIRMED=1 MAX_CALLS=N")
    raw = os.environ.get("PROVISO_MAX_CALLS", "")
    if not raw.isascii() or not raw.isdecimal() or not 1 <= int(raw) <= 500:
        raise ValueError("Set MAX_CALLS to 1–500, at or below verified free quota. Quota is not checked automatically.")
    for name in (*INPUTS, "experiments/final_benchmark.py"):
        if not (root / name).is_file():
            raise ValueError(f"Missing {name}; run from the original project.")
    print("Live opt-in: resumes original checkpoints. Do not run a second evaluator.", flush=True)
    invoke(root, mode, "--max-calls", raw)
    report = read_json(root / "runs" / f"test_answer_{mode}_report.json")
    if report["complete_questions"] != report["planned_questions"]:
        raise ValueError("Paired cohort incomplete; checkpoint saved. Recheck free quota before resuming.")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("mode", choices=("offline", "sample", "diagnostic"))
    p.add_argument("--require-sample", action="store_true")
    a = p.parse_args()
    try:
        if a.mode == "offline":
            offline(a.root.resolve(), a.require_sample)
        else:
            live(a.root.resolve(), a.mode)
    except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.CalledProcessError) as e:
        print(f"Proviso eval stopped: {e}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
