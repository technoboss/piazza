# API: reactions and comments

from datetime import timedelta

import pytest

from helpers import comment, make_post, react


@pytest.fixture
def tech_post(client, clock, headers):
    """One live Tech post by Olga."""
    return make_post(client, headers["olga"], "Tech", clock.now + timedelta(days=30)).json()["post_id"]


def test_repeating_the_same_reaction_does_not_add_a_second_one(client, headers, tech_post):
    for _ in range(3):
        response = react(client, headers["nick"], tech_post, "like")
        assert response.status_code == 200
    assert (response.json()["likes"], response.json()["dislikes"]) == (1, 0)


def test_switching_a_reaction_replaces_it(client, headers, tech_post):
    react(client, headers["nick"], tech_post, "like")
    switched = react(client, headers["nick"], tech_post, "dislike").json()
    assert (switched["likes"], switched["dislikes"]) == (0, 1)  # moved, not added
    back = react(client, headers["nick"], tech_post, "like").json()
    assert (back["likes"], back["dislikes"]) == (1, 0)


def test_invalid_reaction_bodies_are_rejected_with_422(client, headers, tech_post):
    url = f"/posts/{tech_post}/reaction"
    for body in ({"value": "love"}, {"value": "LIKE"}, {"value": ""}, {"type": "like"}, {}):
        assert client.put(url, headers=headers["nick"], json=body).status_code == 422, body


def test_empty_or_blank_comments_are_rejected(client, headers, tech_post):
    for body in ("", "   "):
        assert comment(client, headers["nick"], tech_post, body).status_code == 422
    assert client.post(f"/posts/{tech_post}/comments", headers=headers["nick"], json={}).status_code == 422


def test_reacting_or_commenting_on_a_missing_post_is_404(client, headers, tech_post):
    assert react(client, headers["nick"], 9999, "like").status_code == 404
    assert comment(client, headers["nick"], 9999).status_code == 404


def test_reactions_and_comments_need_a_token(client, tech_post):
    assert client.put(f"/posts/{tech_post}/reaction", json={"value": "like"}).status_code == 401
    assert client.post(f"/posts/{tech_post}/comments", json={"body": "hi"}).status_code == 401


def test_author_may_comment_on_their_own_post_but_not_react(client, headers, tech_post):
    assert comment(client, headers["olga"], tech_post, "my own comment").status_code == 201
    assert react(client, headers["olga"], tech_post, "like").status_code == 403


def test_check_order_expired_beats_own_post(client, clock, headers, tech_post):
    clock.advance(days=31)  # the post has expired
    assert react(client, headers["olga"], tech_post, "like").status_code == 409  # 409 is checked before 403
