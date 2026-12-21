# Operating procedure

An order number belongs to the counter and is unique for the year. A second submission of
the same order is a lookup. If any dispatch field changed, the counter must be told of
the discrepancy. The first request remains authoritative.

The sender drains the queue with consecutive ticks once per minute and resumes from the ledger, including after interruption.
A label once booked must eventually be delivered exactly once when the courier is available.
The courier accepts a stable external reference and returns the same label on replay.
Temporary loss of the reply is normal. A stuck job can be inspected with list.

Use the manifest after a shift. Its UTF-8 CSV rows must cover every dispatched order
once, in confirmation order. The scanner clock has one-second resolution. The export
runs off-shift without writes. An empty manifest still has a header.
