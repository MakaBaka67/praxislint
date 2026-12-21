from .feed import page
from .model import Job
from .search import Index


class Desk:
    def __init__(self):
        self.editions = {}
        self.withdrawn = {}
        self.search = Index()

    def accept(self, name, revision, text):
        if not name or not name.isascii() or revision <= 0 or not 0 < len(text) <= 60000:
            raise ValueError('invalid submission')
        published = self.editions.get(name)
        floor = self.withdrawn.get(name, 0)
        if published:
            floor = max(floor, published.revision)
        if revision <= floor:
            return None
        return Job(name, revision, text)

    def finish(self, result):
        if self.withdrawn.get(result.name, 0) >= result.revision:
            return False
        self.editions[result.name] = result
        self.search.put(result)
        return True

    def withdraw(self, name, revision):
        self.withdrawn[name] = max(self.withdrawn.get(name, 0), revision)
        item = self.editions.get(name)
        if item and item.revision <= revision:
            del self.editions[name]

    def feed(self, limit=20, cursor=None):
        return page(self.editions, limit, cursor)
