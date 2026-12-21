CREATE TABLE IF NOT EXISTS stays (
    id INTEGER PRIMARY KEY,
    site TEXT NOT NULL,
    code TEXT NOT NULL,
    berth TEXT NOT NULL,
    vessel TEXT NOT NULL,
    arrival INTEGER NOT NULL,
    departure INTEGER NOT NULL CHECK(departure > arrival),
    amount INTEGER NOT NULL CHECK(amount > 0),
    cancelled INTEGER,
    refund INTEGER NOT NULL DEFAULT 0 CHECK(refund BETWEEN 0 AND amount),
    UNIQUE(site, code)
);
CREATE INDEX IF NOT EXISTS by_berth ON stays(site, berth, arrival)
    WHERE cancelled IS NULL;

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    stay INTEGER NOT NULL REFERENCES stays(id),
    action TEXT NOT NULL,
    available INTEGER NOT NULL,
    generation INTEGER NOT NULL DEFAULT 0,
    finished INTEGER,
    UNIQUE(stay, action)
);
CREATE INDEX IF NOT EXISTS wakeup ON tasks(available) WHERE finished IS NULL;

CREATE TABLE IF NOT EXISTS receipts (
    task INTEGER PRIMARY KEY REFERENCES tasks(id),
    cents INTEGER NOT NULL,
    issued INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rewards (
    vessel TEXT PRIMARY KEY,
    points INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS readings (
    site TEXT NOT NULL,
    berth TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK(sequence >= 1),
    observed INTEGER NOT NULL,
    meter TEXT NOT NULL,
    watt_hours INTEGER NOT NULL CHECK(watt_hours >= 0),
    consumed INTEGER NOT NULL CHECK(consumed >= 0),
    PRIMARY KEY(site, berth, sequence),
    UNIQUE(site, berth, observed)
);
CREATE INDEX IF NOT EXISTS by_time ON readings(observed, site, berth);
