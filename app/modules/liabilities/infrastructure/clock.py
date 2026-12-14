from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo


class SystemClock:
    def today(self, timezone: str) -> date:
        return datetime.now(UTC).astimezone(ZoneInfo(timezone)).date()
