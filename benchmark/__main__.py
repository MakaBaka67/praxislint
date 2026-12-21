import argparse
import json

from . import SUITES, inputs, read, review


def main():
    parser = argparse.ArgumentParser(description='Blind PraxisLint benchmark')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('inputs')
    commands.add_parser('grade').add_argument('answers')
    scoring = commands.add_parser('score')
    scoring.add_argument('answers')
    scoring.add_argument('grades')
    for command in commands.choices.values():
        command.add_argument('--suite', choices=SUITES, default='basic')
    args = parser.parse_args()
    try:
        if args.command == 'inputs':
            result = inputs(suite=args.suite)
        elif args.command == 'grade':
            result = review(read(args.answers), suite=args.suite)
        else:
            grades = read(args.grades)
            if grades is None:
                raise ValueError('Expected grades object')
            result = review(read(args.answers), grades, suite=args.suite)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
