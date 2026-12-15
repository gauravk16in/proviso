import argparse
import os
from getpass import getpass

import uvicorn


def main():
    parser = argparse.ArgumentParser(description="Launch the local Proviso workspace")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--pilot", action="store_true", help="Require locally provisioned accounts and use the pilot workspace")
    parser.add_argument("--gemini", action="store_true", help="Enable explicit live answer requests")
    parser.add_argument("--demo", action="store_true", help="Use offline lexical ranking and an in-memory clause graph")
    parser.add_argument("--study-model", metavar="DIRECTORY", help="Opt-in frozen parent-clause experiment using local BGE ONNX and live HydraDB")
    parser.add_argument("--review-model", metavar="DIRECTORY", help="Use trained retrieval for the 17 standard review questions and live BGE for free-form actions")
    parser.add_argument("--review-graph", action="store_true", help="Enable the experimental graph reranker for standard questions")
    args = parser.parse_args()
    if args.pilot and (args.gemini or args.study_model or args.review_model or args.review_graph):
        parser.error("--pilot uses the local evidence workflow.")
    os.environ["PROVISO_PILOT"] = "1" if args.pilot else "0"
    if args.pilot:
        args.demo = True
    if args.review_model and (args.study_model or args.demo or args.gemini):
        parser.error("--review-model is a separate live, local-only retrieval mode")
    if args.review_graph and not args.review_model:
        parser.error("--review-graph requires --review-model")
    os.environ["PROVISO_REVIEW_MODE"] = "1" if args.review_model else "0"
    os.environ["PROVISO_REVIEW_GRAPH"] = "1" if args.review_graph else "0"
    if args.study_model and (args.demo or args.gemini):
        parser.error("--study-model requires live retrieval with Gemini disabled")
    os.environ["PROVISO_STUDY_MODEL"] = args.study_model or args.review_model or ""
    if args.demo and args.gemini:
        parser.error("--demo runs entirely offline")
    os.environ["PROVISO_DEMO"] = "1" if args.demo else "0"
    if args.gemini:
        key = os.environ.get("GEMINI_API_KEY") or getpass("Gemini API key (hidden): ")
        if not key.strip():
            parser.error("An API key is required with --gemini")
        os.environ["GEMINI_API_KEY"] = key.strip()
        os.environ["PROVISO_ENABLE_GEMINI"] = "1"
    else:
        os.environ["PROVISO_ENABLE_GEMINI"] = "0"
    print(f"\nProviso workspace: http://127.0.0.1:{args.port}")
    print("Gemini: " + ("enabled on explicit request" if args.gemini else "disabled; zero API requests"))
    uvicorn.run("proviso_app.server:app", host="127.0.0.1", port=args.port, log_level="info", proxy_headers=not args.pilot)


if __name__ == "__main__":
    main()
