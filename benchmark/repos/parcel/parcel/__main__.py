import argparse
import json

from .counter import book
from .courier import Courier
from .dispatcher import tick
from .export import manifest
from .storage import connect


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='action', required=True)
    booking = commands.add_parser('book')
    booking.add_argument('code')
    booking.add_argument('route')
    booking.add_argument('grams', type=int)
    commands.add_parser('tick')
    commands.add_parser('list')
    route = commands.add_parser('manifest')
    route.add_argument('path')
    args = parser.parse_args()
    db = connect('parcel.db')
    try:
        if args.action == 'book':
            print(json.dumps(book(db, args.code, args.route, args.grams)))
        elif args.action == 'tick':
            print(tick(db, Courier(db)))
        elif args.action == 'manifest':
            manifest(db, args.path)
        else:
            for row in db.execute('SELECT code, state, label FROM orders ORDER BY rowid'):
                print(*row)
    finally:
        db.close()


if __name__ == '__main__':
    main()
