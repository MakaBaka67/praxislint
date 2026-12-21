from .handlers import receipt_job, rewards_job
from .queue import claim, finish

HANDLERS = {"sale": receipt_job, "credit": receipt_job, "loyalty": rewards_job}


def tick(db, clock):
    task = claim(db, clock())
    if task is None:
        return False
    HANDLERS[task.action](db, task, clock())
    finish(db, task, clock())
    return True


def run(db, clock, limit=100):
    processed = 0
    while processed < limit and tick(db, clock):
        processed += 1
    return processed
