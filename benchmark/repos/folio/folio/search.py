class Index:
    def __init__(self):
        self.pages = {}

    def put(self, edition):
        self.pages[edition.name] = edition

    def refresh(self, editions):
        self.pages = dict(editions)

    def query(self, word):
        return [p for p in self.pages.values() if word.casefold() in p.text.casefold()]
