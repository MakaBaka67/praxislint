class Router:
    """Register local handlers used by the desk terminal."""

    def __init__(self):
        self.routes = {}

    def register(self, method, path):
        def attach(handler):
            key = (method, path)
            if key in self.routes:
                raise ValueError("Duplicate route")
            self.routes[key] = handler
            return handler
        return attach

    def get(self, path):
        return self.register("GET", path)

    def post(self, path):
        return self.register("POST", path)

    def call(self, db, now, method, path, params):
        handler = self.routes.get((method, path))
        if handler is None:
            raise ValueError("Unknown route")
        if not isinstance(params, dict):
            raise ValueError("Expected object")
        try:
            return handler(db, now, params)
        except KeyError as exc:
            raise ValueError(f"Missing field {exc}") from exc
