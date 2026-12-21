from .power import intake, reports as meter_reports
from . import groups, queue, reports, schedule
from .router import Router

api = Router()


@api.post("/stays")
def register(db, now, params):
    return schedule.book(db, now, params)


@api.post("/groups")
def convoy(db, now, params):
    return groups.reserve(db, now, params["entries"])


@api.post("/cancel")
def cancel(db, now, params):
    return schedule.cancel(db, now, params["site"], params["code"])


@api.get("/utilization")
def hours(db, now, params):
    return reports.utilization(db, params["start"], params["end"])


@api.get("/statement")
def transactions(db, now, params):
    return reports.statement(db, params["site"], params["code"])


@api.get("/balance")
def points(db, now, params):
    return reports.balance(db, params["vessel"])


@api.get("/queue")
def backlog(db, now, params):
    return queue.pending(db)


@api.post("/readings")
def readings(db, now, params):
    return intake.load(db, now, params["events"])


@api.get("/power")
def energy(db, now, params):
    return meter_reports.power(db, params["start"], params["end"])


@api.get("/meters/stale")
def overdue(db, now, params):
    return meter_reports.meters(db, now, params["max_age"])
