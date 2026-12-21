# Parcel Desk

A dispatch terminal for a small warehouse. Incoming orders arrive from one counter.
One courier terminal imports the next route file and one dispatcher ticks the queue.
Run from the repository root with Python 3.10 or newer.

```sh
python3 -m parcel book PK-14 east 900
python3 -m parcel tick
python3 -m parcel list
python3 -m parcel manifest route.csv
python3 -m unittest discover -s tests
```

The courier directory is a local simulator. The ledger stays in the current directory.
Rates are in cents. See docs/operations.md for business constraints and recovery.
