# Folio

A small publishing service for a reading room. A single coordinator accepts revisions,
hands out work to local renderers, and serves the public catalogue. The coordinator
serializes calls. A renderer may finish much later and in any order.

```sh
python3 -m folio
python3 -m unittest discover -s tests
```

The demo uses an in-memory session. A snapshot is the supported transfer mechanism
between sessions. See docs/editorial.md and docs/transfer.md.
