import csv
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from .tables import snapshot


def encode(table):
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=table.columns)
    writer.writeheader()
    writer.writerows(table.rows)
    return stream.getvalue().encode("utf8")


def write_archive(stream, tables, start, end):
    counts = {}
    with ZipFile(stream, "w") as archive:
        for table in tables:
            archive.writestr(table.name, encode(table))
            counts[table.name] = len(table.rows)
        manifest = {"version": 1, "start": start, "end": end, "rows": counts}
        archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True))
    return manifest


def publish(db, directory, start, end):
    tables = snapshot(db, start, end)
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"shift-{start}-{end}.zip"
    temp = NamedTemporaryFile(dir=folder, prefix=".shift-", delete=False)
    try:
        with temp:
            info = write_archive(temp, tables, start, end)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, target)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return {"archive": str(target), **info}
