"""Frozen experimental retrieval over real SelfGraph/HydraDB source edges."""
from collections import defaultdict
from . import semantic
from .study_rank import rank


async def compare(graph, doc, nodes, scores, costs, *, batched=True):
    prefix = semantic.prefix(doc)
    seeds = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:10]
    links = defaultdict(set)
    sources = {prefix + f's{seed}':seed for seed in seeds}
    if batched:
        # Bound the number of distinct source/target pairs for this relation.
        # A larger result is rejected instead of silently dropping evidence.
        limit=len(seeds)*len(nodes)+1
        rows=await graph.store.match_edges(graph.namespace, from_label="Entity",to_label="Entity",
                                           type="PART_OF",from_in=list(sources),current_only=True,limit=limit)
        if len(rows)>=limit:
            raise RuntimeError("Parent traversal truncated")
        edges=[(r["from_id"],r["type"],r["to_id"]) for r in rows]
    else:
        edges=[]
        for source in sources:
            near=await graph.neighbors(source,depth=1,direction="out",types=["PART_OF"],limit=len(nodes))
            if near.truncated:
                raise RuntimeError("Parent traversal truncated")
            edges.extend((e.from_entity,e.type,e.to_entity) for e in near.relations)
    for source,relation,target_id in edges:
        target=target_id.removeprefix(prefix)
        if source not in sources or relation!="PART_OF" or not target_id.startswith(prefix) or target not in nodes:
            raise RuntimeError("Unexpected or out-of-document dependency returned by store")
        links[sources[source]].add((relation,nodes[target].span_id))
    vector = rank(scores,costs,{},'vector')
    selected = rank(scores,costs,links,'siblings')
    paths = [[(f's{a}',r,f's{b}')] for a in sorted(links) for r,b in sorted(links[a])
             if a in selected and b in selected]
    return vector, selected, seeds, paths, links
