import re

from .pricing import HOUR, MAX_HOURS

IDENTIFIER = re.compile(r"[A-Z0-9-]{1,24}")
SITES = {"EAST", "WEST"}


def key(site, code):
    if not isinstance(site, str) or site not in SITES:
        raise ValueError("Unknown site")
    identifier(code)
    return site, code


def identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid identifier")
    return value


def interval(start, end):
    if any(type(x) is not int or x % HOUR or not 0 <= x <= 4102444800 for x in (start, end)):
        raise ValueError("Expected full UTC hours through 2100-01-01")
    if start >= end:
        raise ValueError("Empty interval")


def reservation(data):
    try:
        site, code = key(data["site"], data["code"])
        berth = identifier(data["berth"])
        vessel = identifier(data["vessel"])
        start, end = data["arrival"], data["departure"]
    except (KeyError, TypeError) as exc:
        raise ValueError("Incomplete reservation") from exc
    interval(start, end)
    if end - start > MAX_HOURS * HOUR:
        raise ValueError("Stay exceeds one week")
    return site, code, berth, vessel, start, end
