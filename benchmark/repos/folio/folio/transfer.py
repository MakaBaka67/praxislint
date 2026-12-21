from dataclasses import asdict
import json
from pathlib import Path

from .desk import Desk
from .model import Edition

MAX = 65536


def save(desk, filename):
    data = {'schema': 1, 'editions': [asdict(p) for p in desk.editions.values()],
            'withdrawn': desk.withdrawn}
    payload = json.dumps(data, ensure_ascii=False)
    if len(payload) > MAX:
        raise ValueError('catalogue too large')
    target = Path(filename)
    tmp = target.with_name(target.name + '.next')
    tmp.write_bytes(payload.encode('utf-8'))
    tmp.replace(target)


def load(filename):
    with open(filename, 'rb') as stream:
        raw = stream.read(MAX + 1)
    if len(raw) > MAX:
        raise ValueError('catalogue too large')
    data = json.loads(raw)
    if data['schema'] != 1:
        raise ValueError('unsupported schema')
    desk = Desk()
    desk.withdrawn.update(data['withdrawn'])
    for row in data['editions']:
        item = Edition(**row)
        desk.editions[item.name] = item
    desk.search.refresh(desk.editions)
    return desk
