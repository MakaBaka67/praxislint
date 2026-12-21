# Desk rules

The terminal calls `harbor.api.api.call(db, now, method, path, params)`.
Pass a JSON object as params, including for GET. Times are Unix seconds in
UTC. The operator clock supplies now. Invalid input or a booking conflict
raises ValueError. Identifiers use 1–24 uppercase ASCII letters, digits
or hyphens. Sites are EAST and WEST.

## Single and group arrivals

POST /stays takes site, code, vessel, berth, arrival and departure. Each
site assigns its own booking codes and berth names. Vessels use the shared
fleet register. A berth accommodates one vessel at a time. The next vessel
can take it at the departure hour. The desk books future arrivals only,
for 1 to 168 hours. Both ends must fall on whole hours.

The result is the recorded stay, including the original amount in cents.
Reusing a code at that site with the same details returns the current
record. Codes remain assigned after cancellation. Different details under
an existing reference constitute a conflict.

A convoy must travel together. POST /groups accepts an entries array of
1–32 reservations with the same fields as a single arrival. Confirm the
whole group in manifest order or leave the schedule unchanged.

## Charges

Each occupied hour starting Monday through Friday costs 600 cents.
Saturday and Sunday hours cost 900 cents.

POST /cancel takes site and code. Before arrival the desk releases the
berth and records a refund. Give full credit with at least 24 hours'
notice, half otherwise. After arrival a stay can no longer be cancelled.
Subsequent cancellation requests return the original decision.

## Reports

* GET /utilization takes start and end on whole hours. Return booked hours
  within that window for each used berth by site, excluding cancellations.
  The ending hour belongs to the next window.
* GET /statement takes site and code. Return all posted entries for that
  booking in task order. Credits are negative. An empty list means no
  entries have been issued.
* GET /balance takes vessel. Earn one point per hour once the stay ends.
  Cancelled reservations earn no points. Points accumulate across sites.
