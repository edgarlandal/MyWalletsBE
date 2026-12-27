from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

# shortcut: zona fija; usar la zona del usuario cuando exista en su perfil.
_ZONE = ZoneInfo("America/Mexico_City")


class MexicoCityClock:
    def today(self) -> date:
        return datetime.now(UTC).astimezone(_ZONE).date()
