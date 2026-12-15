"""Evidence rerankers. All candidates and costs come from the same rank input."""
from collections import defaultdict

METHODS = ('vector', 'adjacent', 'frozen', 'typed', 'parent', 'siblings')


def span_links(nodes, edges):
    result = defaultdict(set)
    for a, relation, b in edges:
        source, target = nodes[a].span_id, nodes[b].span_id
        if source != target:
            result[source].add((relation, target))
    return result


def rank(scores, costs, links, method):
    candidates = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:20]
    adjusted = dict((i,scores[i]) for i in candidates)
    for seed in candidates[:2 if method == 'frozen' else 3]:
        if method == 'adjacent':
            targets = [('adjacent',seed-1),('adjacent',seed+1)]
        elif method == 'frozen':
            targets = [(r,t) for r,t in links.get(seed,()) if r=='HAS_SUBCLAUSE']
        elif method == 'parent':
            targets = [(r,t) for r,t in links.get(seed,()) if r=='PART_OF']
        elif method == 'typed':
            targets = links.get(seed, ())
        else:
            targets = ()
        for relation, target in targets:
            if target in adjusted:
                adjusted[target] = max(adjusted[target], scores[target]+(.75 if method == 'frozen' else .65)*max(0,scores[seed]-scores[target]))
    if method == 'siblings':
        # Multiple clauses pointing to one introductory span corroborate its relevance.
        children = defaultdict(list)
        for source in candidates[:10]:
            for relation,target in links.get(source, ()):
                if relation == 'PART_OF' and target in adjusted:
                    children[target].append(scores[source])
        for parent, support in children.items():
            if len(support)>=2:
                adjusted[parent] += .75 * max(0, (sum(sorted(support,reverse=True)[:2])/2)-scores[parent])
    order = sorted(candidates,key=lambda i:(-adjusted[i],i))
    remaining=512
    selected=[]
    for i in order:
        if costs[i] <= remaining:
            selected.append(i)
            remaining -= costs[i]
            if len(selected)==5: break
    return selected
