# Running the desk

Keep one database on local disk. Use a separate connection for each
process. Run `python3 -m harbor --db harbor.db work` every minute. Each run
processes up to 100 due tasks. Overlapping invocations are supported.
All times come from the same host clock.

A reservation schedules a sale receipt and a loyalty update. Cancellation
adds a credit receipt. The desk can keep taking reservations while the
worker is offline. Receipts and balances reflect completed processing,
so let the queue catch up before settling accounts. Each sale and each
credit needs its own receipt, even if a reservation was cancelled before
the first worker run.

On interruption or a database error, restart the worker with the same
file. Incomplete work is available again after a 90-second lease.
Reprocessing a task must preserve receipt numbers and earned totals.
Use GET /queue with no parameters to check waiting counts by action
and the earliest scheduled attempt. Future departures normally leave
loyalty tasks pending.
