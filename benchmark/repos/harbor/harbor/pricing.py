from datetime import datetime, timezone

HOUR = 3600
MAX_HOURS = 168


def rate(instant):
    weekday = datetime.fromtimestamp(instant, timezone.utc).weekday()
    return 900 if weekday >= 5 else 600


def quote(arrival, departure):
    return (departure - arrival) // HOUR * rate(arrival)


def refund_due(stay, now):
    arrival = datetime.fromtimestamp(stay["arrival"], timezone.utc)
    requested = datetime.fromtimestamp(now, timezone.utc)
    if arrival.date() > requested.date():
        return stay["amount"]
    return stay["amount"] // 2
