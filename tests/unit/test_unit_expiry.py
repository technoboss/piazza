# UNIT: the expiry rule on its own, with no HTTP and no database row.
# Rule: a post is expired when now >= expires_at (the boundary counts as expired).

from datetime import datetime, timedelta
from types import SimpleNamespace

from app.services import is_expired

EXPIRES = datetime(2027, 1, 15, 12, 0, 0)


def _post():
    # is_expired only reads expires_at, so a tiny stand-in object is enough
    return SimpleNamespace(expires_at=EXPIRES)


def test_post_is_live_one_second_before_expiry(monkeypatch):
    monkeypatch.setattr("app.services.utcnow", lambda: EXPIRES - timedelta(seconds=1))
    assert is_expired(_post()) is False


def test_post_is_expired_exactly_at_expiry(monkeypatch):
    monkeypatch.setattr("app.services.utcnow", lambda: EXPIRES)
    assert is_expired(_post()) is True


def test_post_is_expired_one_second_after_expiry(monkeypatch):
    monkeypatch.setattr("app.services.utcnow", lambda: EXPIRES + timedelta(seconds=1))
    assert is_expired(_post()) is True
