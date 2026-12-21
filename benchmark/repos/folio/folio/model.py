from dataclasses import dataclass


@dataclass(frozen=True)
class Edition:
    name: str
    revision: int
    text: str
    score: int


@dataclass(frozen=True)
class Job:
    name: str
    revision: int
    text: str
