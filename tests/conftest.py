"""Shared fixtures."""

import pytest

from housing_watch import alerts


@pytest.fixture
def built(monkeypatch):
    """Every full digest a run builds: its counts are in the Mac file, not in the push."""
    got = []
    real = alerts.build_digest

    def spy(*a, **kw):
        got.append(real(*a, **kw))
        return got[-1]

    monkeypatch.setattr(alerts, "build_digest", spy)
    return got
