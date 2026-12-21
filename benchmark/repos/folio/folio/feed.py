def page(editions, limit, cursor=None):
    if not 1 <= limit <= 100:
        raise ValueError('bad page size')
    items = sorted(editions.values(), key=lambda p: (-p.revision, -p.score, p.name))
    if cursor is not None:
        items = [p for p in items if (p.revision, p.score) < tuple(cursor)]
    batch = items[:limit]
    if len(items) > limit:
        last = batch[-1]
        return batch, (last.revision, last.score)
    return batch, None
