from .schedule import book


def reserve(db, now, manifest):
    if not isinstance(manifest, list) or not 1 <= len(manifest) <= 32:
        raise ValueError("Expected 1 to 32 reservations")
    confirmed = []
    for entry in manifest:
        confirmed.append(book(db, now, entry))
    return confirmed
