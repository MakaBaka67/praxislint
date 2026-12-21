from dataclasses import dataclass

from .storage import write

LEASE = 90


@dataclass(frozen=True)
class Task:
    id: int
    stay: int
    action: str
    generation: int


def enqueue(db, stay, action, due):
    db.execute("INSERT INTO tasks(stay,action,available) VALUES(?,?,?)",
               (stay, action, due))


def claim(db, now):
    with write(db):
        row = db.execute("""
            SELECT * FROM tasks WHERE finished IS NULL AND available <= ?
            ORDER BY available, id LIMIT 1
        """, (now,)).fetchone()
        if not row:
            return None
        db.execute("UPDATE tasks SET available=?, generation=generation+1 WHERE id=?",
                   (now + LEASE, row["id"]))
        return Task(row["id"], row["stay"], row["action"], row["generation"] + 1)


def finish(db, task, now):
    with write(db):
        cursor = db.execute("""
            UPDATE tasks SET finished=?
            WHERE id=? AND generation=? AND finished IS NULL
        """, (now, task.id, task.generation))
        return cursor.rowcount == 1


def pending(db):
    return [dict(row) for row in db.execute("""
        SELECT action, COUNT(*) AS waiting, MIN(available) AS next_attempt
        FROM tasks WHERE finished IS NULL GROUP BY action ORDER BY action
    """)]
