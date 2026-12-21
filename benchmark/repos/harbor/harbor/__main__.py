import argparse
from contextlib import closing
import json
import sqlite3
import time

from .api import api
from .export.archive import publish
from .power.file import import_file
from .storage import connect
from .worker import run


def clock():
    return int(time.time())


def main():
    parser = argparse.ArgumentParser(description="Marina desk")
    parser.add_argument("--db", default="harbor.db")
    commands = parser.add_subparsers(required=True, dest="command")
    request = commands.add_parser("request")
    request.add_argument("method", choices=["GET", "POST"])
    request.add_argument("route")
    request.add_argument("params", nargs="?", default="{}")
    ingest = commands.add_parser("ingest")
    ingest.add_argument("file")
    export = commands.add_parser("export")
    export.add_argument("directory")
    export.add_argument("start", type=int)
    export.add_argument("end", type=int)
    commands.add_parser("work")
    commands.add_parser("routes")
    args = parser.parse_args()
    if args.command == "routes":
        for method, path in sorted(api.routes):
            print(method, path)
        return
    try:
        with closing(connect(args.db)) as db:
            if args.command == "work":
                result = {"processed": run(db, clock)}
            elif args.command == "ingest":
                result = import_file(db, args.file, clock())
            elif args.command == "export":
                result = publish(db, args.directory, args.start, args.end)
            else:
                result = api.call(db, clock(), args.method, args.route, json.loads(args.params))
        print(json.dumps(result))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
