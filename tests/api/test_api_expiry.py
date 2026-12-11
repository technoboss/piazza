# API: expiry, tested immediately before, exactly at and after the boundary.

from datetime import timedelta

import pytest

from helpers import browse, comment, make_post, react


@pytest.fixture
def post_expiring_at_noon(client, clock, headers):
    """A Tech post that expires exactly 1 hour after the clock's start."""
    expires = clock.now + timedelta(hours=1)
    post_id = make_post(client, headers["olga"], "Tech", expires).json()["post_id"]
    return post_id, expires


# offset from the expiry moment, expected result, label
BOUNDARY = [
    (timedelta(seconds=-1), "accepted", "one second before"),
    (timedelta(0), "rejected", "exactly at"),
    (timedelta(seconds=1), "rejected", "one second after"),
]


@pytest.mark.parametrize("offset,outcome,label", BOUNDARY, ids=[b[2] for b in BOUNDARY])
def test_reaction_at_the_expiry_boundary(client, clock, headers, post_expiring_at_noon, offset, outcome, label):
    post_id, expires = post_expiring_at_noon
    clock.set(expires + offset)
    response = react(client, headers["nick"], post_id, "like")
    assert response.status_code == (200 if outcome == "accepted" else 409)


@pytest.mark.parametrize("offset,outcome,label", BOUNDARY, ids=[b[2] for b in BOUNDARY])
def test_comment_at_the_expiry_boundary(client, clock, headers, post_expiring_at_noon, offset, outcome, label):
    post_id, expires = post_expiring_at_noon
    clock.set(expires + offset)
    response = comment(client, headers["nick"], post_id)
    assert response.status_code == (201 if outcome == "accepted" else 409)


def test_status_flips_from_live_to_expired_at_the_boundary(client, clock, headers, post_expiring_at_noon):
    post_id, expires = post_expiring_at_noon
    status_at = lambda moment: (clock.set(moment), client.get(f"/posts/{post_id}", headers=headers["olga"]).json()["status"])[1]
    assert status_at(expires - timedelta(seconds=1)) == "Live"
    assert status_at(expires) == "Expired"
    assert status_at(expires + timedelta(seconds=1)) == "Expired"


def test_status_filter_separates_live_from_expired(client, clock, headers):
    short = make_post(client, headers["olga"], "Tech", clock.now + timedelta(hours=1), title="short").json()["post_id"]
    long = make_post(client, headers["olga"], "Tech", clock.now + timedelta(days=30), title="long").json()["post_id"]
    clock.advance(hours=2)
    assert [p["post_id"] for p in browse(client, headers["nick"], status="Live").json()] == [long]
    assert [p["post_id"] for p in browse(client, headers["nick"], status="Expired").json()] == [short]
    assert len(browse(client, headers["nick"]).json()) == 2  # no filter: both are listed


def test_expiry_sent_with_an_offset_is_stored_as_the_same_utc_moment(client, clock, headers):
    # 11:00 at +02:00 is 09:00 UTC, the clock's start, so this must be rejected
    body = {"title": "t", "body": "b", "topics": ["Tech"], "expires_at": "2027-01-15T11:00:00+02:00"}
    assert client.post("/posts", headers=headers["olga"], json=body).status_code == 422
    body["expires_at"] = "2027-01-15T12:00:00+02:00"  # 10:00 UTC, one hour ahead
    created = client.post("/posts", headers=headers["olga"], json=body).json()
    assert created["expires_at"] == "2027-01-15T10:00:00Z"
