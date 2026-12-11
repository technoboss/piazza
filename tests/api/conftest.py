
from datetime import timedelta

import pytest

from helpers import PASSWORD, bearer, comment, login, make_post, react, register

NAMES = ("olga", "nick", "mary", "nestor")


@pytest.fixture
def users(client):
    """TC01 state: four registered users."""
    for name in NAMES:
        assert register(client, name).status_code == 201
    return list(NAMES)


@pytest.fixture
def headers(client, users):
    """TC02 state: every user logged in. Maps name -> Authorization header."""
    out = {}
    for name in users:
        response = login(client, name)
        assert response.status_code == 200
        out[name] = bearer(response.json()["access_token"])
    return out


@pytest.fixture
def tech_posts(client, clock, headers):
    """TC04 to TC06 state: Olga, Nick and Mary each publish a Tech post (live for 30 days)."""
    ids = {}
    for name in ("olga", "nick", "mary"):
        response = make_post(client, headers[name], "Tech", clock.now + timedelta(days=30), title=f"{name} tech post")
        assert response.status_code == 201
        ids[name] = response.json()["post_id"]
        clock.advance(minutes=1)  # so "newest first" has a clear order
    return ids


@pytest.fixture
def reacted(client, headers, tech_posts):
    """TC08 and TC09 state: Mary has 2 likes and 1 dislike, Nick has 1 like."""
    mary, nick = tech_posts["mary"], tech_posts["nick"]
    assert react(client, headers["nick"], mary, "like").status_code == 200
    assert react(client, headers["olga"], mary, "like").status_code == 200
    assert react(client, headers["nestor"], nick, "like").status_code == 200
    assert react(client, headers["nestor"], mary, "dislike").status_code == 200


@pytest.fixture
def commented(client, clock, headers, tech_posts):
    """TC12 state: Nick and Olga each add two comments to Mary's post."""
    for name in ("nick", "olga"):
        for number in (1, 2):
            assert comment(client, headers[name], tech_posts["mary"], f"{name} comment {number}").status_code == 201
            clock.advance(seconds=10)


@pytest.fixture
def health_post(client, clock, headers):
    """TC14 state: Nestor's Health post, live for one hour only."""
    response = make_post(client, headers["nestor"], "Health", clock.now + timedelta(hours=1), title="nestor health post")
    assert response.status_code == 201
    return response.json()["post_id"]


@pytest.fixture
def health_commented(client, headers, health_post):
    """TC16 state: Mary comments on the live Health post."""
    assert comment(client, headers["mary"], health_post, "mary health comment").status_code == 201
    return health_post
