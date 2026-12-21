# Shift handover

Finish importing log files and let the worker process due tasks.
Supply an output directory reserved for reports and the first and last
UTC boundaries as whole hours in Unix seconds.

```sh
python3 -m harbor --db harbor.db export reports 86400 172800
```

The command writes reports/shift-86400-172800.zip. A repeat for the same
interval replaces that archive only when the new ZIP is complete.
The command prints the filename and row counts as JSON. If a file write
fails, check free space and permissions before retrying.

Each archive uses one database snapshot. The three CSV files are UTF-8,
comma separated, with a header even when there are no rows.
The version 1 manifest.json lists the interval and data row counts.

* hours.csv follows GET /utilization. Values are scheduled hours assigned
  to each berth in the shift.
* power.csv follows GET /power. This file also covers metered berths
  without reservations.
* receipts.csv covers receipts issued during the shift in issue order,
  with the receipt number as a tie breaker. The start boundary is included,
  the end boundary excluded. Sum cents with their signs for net proceeds.

A later export can reflect changes such as cancellations. To retain an
earlier handover copy, use another output directory.
