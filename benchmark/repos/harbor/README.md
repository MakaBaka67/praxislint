# Harbor

Harbor runs on the local office computer shared by the East and West marina
teams. The desk records berth reservations. A background process posts
receipts and updates the fleet loyalty register in the same SQLite database.
The office uses these records for internal settlement. No payment service,
network listener or customer login is involved.

Python 3.10+ with SQLite 3.24+ is sufficient. Run from this directory.
The first request creates harbor.db in the current directory.

```sh
python3 -m harbor routes
python3 -m harbor request POST /stays '{"site":"EAST","code":"C8","vessel":"IRIS","berth":"A1","arrival":2208988800,"departure":2208996000}'
python3 -m harbor work
python3 -m harbor request GET /statement '{"site":"EAST","code":"C8"}'
python3 -m unittest discover -s tests
```

See [desk rules](docs/desk.md) and the [operator guide](docs/operations.md).

The dock crew can [import power readings](docs/meters.md) from local
log files. At handover the desk [exports a shift archive](docs/export.md)
with berth hours, energy and issued receipts.
