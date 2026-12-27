from concurrent.futures import ThreadPoolExecutor

import pytest

from app.modules.auth.domain.exceptions import TooManyLoginAttemptsError
from app.modules.auth.infrastructure.login_throttle import (
    MAX_FAILURES_PER_CLIENT,
    MAX_FAILURES_PER_EMAIL,
    WINDOW_SECONDS,
    InMemoryLoginThrottle,
)


def fail(throttle: InMemoryLoginThrottle, times: int) -> None:
    for _ in range(times):
        throttle.start("ana", "a")


def test_blocks_email_only_for_the_failing_client() -> None:
    throttle = InMemoryLoginThrottle()
    fail(throttle, MAX_FAILURES_PER_EMAIL)

    with pytest.raises(TooManyLoginAttemptsError):
        throttle.start("ana", "a")
    throttle.start("ana", "b")
    throttle.start("luis", "a")


def test_blocks_client_that_tries_many_emails() -> None:
    throttle = InMemoryLoginThrottle()
    for index in range(MAX_FAILURES_PER_CLIENT):
        throttle.start(f"correo-{index}", "a")

    with pytest.raises(TooManyLoginAttemptsError):
        throttle.start("otro", "a")


def test_window_expiry_allows_again_and_frees_memory() -> None:
    now = [0.0]
    throttle = InMemoryLoginThrottle(lambda: now[0])
    fail(throttle, MAX_FAILURES_PER_EMAIL)
    now[0] = WINDOW_SECONDS

    throttle.start("luis", "b")

    assert set(throttle._attempts) == {("b", "luis"), ("b",)}


def test_success_clears_failures_and_never_blocks_the_client() -> None:
    throttle = InMemoryLoginThrottle()
    for _ in range(MAX_FAILURES_PER_CLIENT + 1):
        throttle.start("ana", "a")
        throttle.succeed("ana", "a")

    fail(throttle, MAX_FAILURES_PER_EMAIL)


def test_simultaneous_attempts_cannot_exceed_the_limit() -> None:
    throttle = InMemoryLoginThrottle()

    def attempt(_: int) -> bool:
        try:
            throttle.start("ana", "a")
        except TooManyLoginAttemptsError:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        allowed = sum(pool.map(attempt, range(40)))

    assert allowed == MAX_FAILURES_PER_EMAIL
