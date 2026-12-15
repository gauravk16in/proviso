# HydraDB and SelfGraph verification

## Product review verification

Chromium opened the actual loopback app against a disposable native HydraDB process and SelfGraph 0.3.0. With the local BGE model and Gemini disabled, the Common Paper NDA standard-question flow returned five spans and two paths. Opening each citation or path node focused its source. Switching to an unrelated free-form query used the live experimental parent-retrieval route, returned five similarity candidates and reported zero paths. The separate offline walkthrough exercised the illustrative override, exact consent highlighting and the return to the review citation.

## Earlier observations

- The original Mac terminal log ran `experiments/legal_graph.py` on ContractNLI training NDA 34. It returned **65 span entities and four relationships**. A live one-hop lookup from span 39 returned spans 40 and 41 via `HAS_LIST_ITEM`, exposing the conditions on a return-or-destroy obligation.
- The later Mac test preparation ran SelfGraph with the deterministic `LegalExtractor` adapter, writing to and reading from HydraDB over Bolt. It logged 123 test NDAs, 10,061 nodes, 3,255 relationships, 68 questions with traversed paths and 38 changed top-five sets. These are historical terminal results; this package does not recreate them merely by opening the UI.
- The recovered pure-Python extractor passed a synthetic text fixture for subclauses, list items, references and defined-term links. Ambiguous duplicate section numbers did not create reference edges. This was an offline unit smoke test, **not** a fresh SDK or database test.
- The cloud workspace had no connection to the Mac checkout, no local container engine or Bolt store, and no SelfGraph or embedding model installed. Live app-to-HydraDB verification and Gemini diagnostic were not rerun here. Offline app demo paths are fixtures, not live HydraDB output.

## Smoke-test the existing local project first

```bash
cd ~/proviso
source .venv/bin/activate
docker ps --filter name=hydradb
# If the existing container is stopped, start it; do not replace it:
# docker start hydradb
curl -fsS http://127.0.0.1:9090/readyz
python -c "from selfgraph import SelfGraph, HydraDBStore; print('SDK imports OK')"
```

An SDK import, readiness endpoint and a graph traversal check different layers. Run the package's live graph smoke check as documented in its README; then launch the workspace without Gemini, run a trace on an indexed development contract, and click the returned edge to confirm that its target evidence is shown. A successful DB health probe is not evidence that the expected graph is present.

## Fresh local HydraDB only (when there is no existing container)

Use the public [HydraDB](https://github.com/hydra-db/hydradb) and [SelfGraph](https://github.com/hydra-db/selfgraph) installation sources. The original successful container was launched as below with the public `latest` image. For publication, record the exact `RepoDigests` used instead of claiming `latest` is a version lock. Do not rerun this block over an existing graph or replace its credential. It binds development interfaces only to localhost.

```bash
mkdir -p .hydradb/store
if [ ! -f .hydradb/auth-token ]; then
  (umask 077; openssl rand -hex 32 > .hydradb/auth-token)
fi
docker run -d --name hydradb \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$PWD/.hydradb/store:/data" \
  -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
  -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:latest
curl -fsS http://127.0.0.1:9090/readyz
```

The readiness request can require a moment before it succeeds. Never publish `.hydradb/`, environment files or model tokens. Match the saved index checkpoint to its matching persistent HydraDB volume. An old checkpoint paired with a newly empty graph database cannot demonstrate retrieval. Use a fresh copy for independent runs rather than altering the original experiments, indexes or caches.
