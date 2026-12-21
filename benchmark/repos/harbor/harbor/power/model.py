from dataclasses import dataclass

from ..inputs import SITES, identifier


def number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Expected integer in [{low}, {high}]")
    return value


@dataclass(frozen=True)
class Reading:
    site: str
    berth: str
    sequence: int
    observed: int
    meter: str
    watt_hours: int

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or data.keys() != cls.__annotations__.keys():
            raise ValueError("Expected exactly the six meter fields")
        site = identifier(data["site"])
        if site not in SITES:
            raise ValueError("Unknown site")
        return cls(
            site,
            identifier(data["berth"]),
            number(data["sequence"], 1, 99999999),
            number(data["observed"], 0, 4102444800),
            identifier(data["meter"]),
            number(data["watt_hours"], 0, 999999999),
        )

    def usage(self, previous):
        if self.observed <= previous.observed:
            raise ValueError("Meter time must advance")
        if self.meter != previous.meter:
            return 0
        if self.watt_hours < previous.watt_hours:
            raise ValueError("Decreasing counter")
        return self.watt_hours - previous.watt_hours
