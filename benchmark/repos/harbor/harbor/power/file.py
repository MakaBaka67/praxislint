import json

from .intake import load


def import_file(db, path, now):
    events = []
    with open(path, encoding="utf8") as stream:
        for n, line in enumerate(stream, 1):
            if n > 500:
                raise ValueError("Split into files of at most 500 records")
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {n}") from exc
    return load(db, now, events)
