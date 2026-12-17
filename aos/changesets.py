"""Change sets: the items across workspace members that must land together, and the cross-member cycle test.

A key is (member role, item id or title). Pure functions: nothing here reads a repository or a store."""
from . import contracts as C


def contract_links(items, contracts, roles):
    """Links for the workspace's with-users contracts. items: [{"key", "member", "files"}], one plan's items.
    An item on a contract's own files is linked to every item of another member that is on a path using it."""
    links = []
    for c in contracts:
        if c.get("change") != "with-users":
            continue
        providers, users = [], []
        for it in items:
            for _, files, uses in C.member_view([c], it["member"], roles):
                if any(C._hit(f, p) for f in it["files"] for p in files):
                    providers.append(it["key"])
                if any(C._hit(f, p) for f in it["files"] for p in uses):
                    users.append(it["key"])
        links += [(p, u) for p in providers for u in users if p != u]
    return links


def group(links):
    """The connected sets of two or more keys, each sorted, joining links directly or through others."""
    parent = {}

    def root(k):
        while parent.setdefault(k, k) != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for a, b in links:
        parent[root(a)] = root(b)
    sets = {}
    for k in list(parent):
        sets.setdefault(root(k), []).append(k)
    return sorted(sorted(v) for v in sets.values() if len(v) > 1)


def cross_cycle(deps):
    """A dependency cycle that passes through more than one member, as a list of keys (first repeated last),
    or None. deps: {key: [keys it depends on]}. A cycle inside one member is not reported."""
    def path(start, goal):
        todo, seen = [(start, [start])], set()
        while todo:
            x, way = todo.pop()
            if x == goal:
                return way
            if x not in seen:
                seen.add(x)
                todo += [(y, way + [y]) for y in deps.get(x, [])]
        return None

    for a, targets in deps.items():
        for b in targets:
            if a[0] != b[0]:
                back = path(b, a)
                if back:
                    return [a] + back
    return None
