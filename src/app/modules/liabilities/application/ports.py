from datetime import date
from typing import Protocol


class Clock(Protocol):
    def today(self, timezone: str) -> date: ...
