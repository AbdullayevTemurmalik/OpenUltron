"""Point a module at a clock of its own, so a test's fake sleeps stay private."""

from __future__ import annotations

import time
from types import ModuleType, SimpleNamespace

import pytest

# Read once, at import: a test elsewhere in the session may be patching the
# stdlib module right now, and a fake copied from it would be faked twice.
_REAL = {name: getattr(time, name) for name in dir(time) if not name.startswith("_")}


def own_clock(
    monkeypatch: pytest.MonkeyPatch, module: ModuleType, **fakes: object
) -> SimpleNamespace:
    """Give ``module`` a private ``time`` object and return it.

    A test that patches ``time.sleep`` on the stdlib module patches it for every
    thread in the session, and this suite starts schedulers and samplers that
    outlive the test that started them. Their waits then land in the test's fake
    sleeps, and a fake that never waits makes them loop: the assistant-tools
    scheduler alone put 1720 of its 15-second waits into one test's list in
    0.3 s. Replacing the module's own ``time`` attribute keeps the fake inside
    the test, because only code in ``module`` reads it.

    Names the test does not fake keep their real values, since a module may
    reach for ``monotonic`` or ``perf_counter`` too.
    """
    clock = SimpleNamespace(**_REAL)
    for name, value in fakes.items():
        setattr(clock, name, value)
    monkeypatch.setattr(module, "time", clock)
    return clock
