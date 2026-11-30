from __future__ import annotations
from dataclasses import dataclass, field, asdict


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class Clip:
    id: str
    start: float
    end: float
    score: float
    title: str
    reason: str
    render: dict = field(default_factory=dict)  # render_id -> {status, file, style, aspect}

    def to_dict(self):
        return asdict(self)
