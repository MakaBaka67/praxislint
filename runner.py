"""Entry point for the isolated, trusted skill directory."""
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import praxislint
    praxislint.CAT = praxislint.ROOT.parent / 'references'
    if sys.argv[1:2] not in (['quick'], ['explain'], ['locate'], ['revise'], ['chains'], ['flows'], ['requests'], ['program'], ['evidence'], ['backlog'], ['audit'], ['wave'], ['coverage'], ['map']):
        raise SystemExit('Use quick, explain, map, locate, chains, flows, requests, evidence, program, revise, backlog, audit, wave or coverage')
    praxislint.main()
