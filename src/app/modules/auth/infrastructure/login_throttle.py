import time
from collections import defaultdict
from collections.abc import Callable
from threading import Lock

from app.modules.auth.domain.exceptions import TooManyLoginAttemptsError

WINDOW_SECONDS = 15 * 60
MAX_FAILURES_PER_EMAIL = 5
MAX_FAILURES_PER_CLIENT = 50


class InMemoryLoginThrottle:
    """Frena intentos fallidos por correo+IP y por IP dentro de una ventana de tiempo.

    El correo nunca se bloquea solo: así un tercero no puede dejar fuera al dueño.

    shortcut: contadores por proceso, se pierden al reiniciar; moverlos a Redis o a la base
    al usar varios workers. Tras un proxy, configurar FORWARDED_ALLOW_IPS o todos los
    usuarios compartirán la IP del proxy.
    """

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._lock = Lock()
        self._attempts: dict[tuple[str, ...], list[float]] = defaultdict(list)

    def start(self, email: str, client: str) -> None:
        """Cuenta el intento antes de verificarlo: los simultáneos no pueden pasarse del límite."""
        now = self._now()
        with self._lock:
            self._drop_expired(now)
            if (
                len(self._attempts.get((client, email), [])) >= MAX_FAILURES_PER_EMAIL
                or len(self._attempts.get((client,), [])) >= MAX_FAILURES_PER_CLIENT
            ):
                raise TooManyLoginAttemptsError
            self._attempts[client, email].append(now)
            self._attempts[(client,)].append(now)

    def succeed(self, email: str, client: str) -> None:
        """Un acceso correcto borra los fallos del correo y no cuenta contra la IP."""
        with self._lock:
            self._attempts.pop((client, email), None)
            if self._attempts.get((client,)):
                self._attempts[(client,)].pop()

    def _drop_expired(self, now: float) -> None:
        for key, times in list(self._attempts.items()):
            times[:] = [moment for moment in times if now - moment < WINDOW_SECONDS]
            if not times:
                del self._attempts[key]
