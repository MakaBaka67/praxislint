# Shore power

Each berth can have one active meter. The dock crew reads a cumulative
counter in whole watt-hours. Use POST /readings with an events array, or
`python3 -m harbor ingest meters.jsonl` with one JSON object per line.
Both accept 1 to 500 readings per submission. Use UTF-8 without a header.

```json
{"site":"EAST","berth":"A1","sequence":1,"observed":86400,"meter":"M17","watt_hours":800}
{"site":"EAST","berth":"A1","sequence":2,"observed":87000,"meter":"M17","watt_hours":990}
```

A stream is local to a site and berth. Start sequence numbers at 1 and
increase by one up to 99999999. Record the observation time in Unix seconds.
Times must advance within each stream and cannot lie in the future.
The same submission can interleave different streams.

When replacing hardware, use a new meter identifier and keep the berth
sequence running. The first reading for a new device establishes its
baseline. Record a final reading before unplugging the old meter.
Counters range from 0 to 999999999 and cannot decrease on the same device.

The response counts new readings under accepted and matching earlier
records under replayed. A failed submission changes no readings. Use the
reported row number to correct the log and resubmit it. If a sequence is
missing, recover the preceding readings first. An existing record cannot
be edited through this interface.

## Desk queries

GET /power takes start and end, aligned to whole UTC hours. The desk
charges the entire difference since the last reading to the shift
containing the later observation. In the example above the shift covering
the second reading gets 190 Wh, even if it starts after the baseline.
A reading at the end boundary belongs to the following shift.
The energy register is independent of the berth reservation schedule.

GET /meters/stale takes max_age in seconds. The response lists known
berths whose last observation is older than that threshold, oldest first.
A berth that has never posted data has no known device.
