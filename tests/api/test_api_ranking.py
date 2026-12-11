# API: the most-active post of a topic. 
# Rule: live posts only, likes plus dislikes,
# comments do not count, ties go to the newest post, then to the lowest id.

from datetime import timedelta

import pytest

from helpers import comment, make_post, react


def _most_active(client, headers, topic="Tech"):
    response = client.get(f"/topics/{topic}/most-active", headers=headers)
    assert response.status_code == 200
    return [p["post_id"] for p in response.json()]


def _post(client, clock, headers, name, topics="Tech", days=30, advance=True):
    post_id = make_post(client, headers[name], topics, clock.now + timedelta(days=days)).json()["post_id"]
    if advance:
        clock.advance(minutes=1)
    return post_id


def test_empty_ranking_when_the_topic_has_no_posts(client, headers):
    assert _most_active(client, headers["olga"], "Sport") == []


def test_empty_ranking_when_every_post_has_expired(client, clock, headers):
    _post(client, clock, headers, "olga", days=1)
    clock.advance(days=2)
    assert _most_active(client, headers["olga"]) == []


def test_posts_with_no_reactions_are_ranked_newest_first(client, clock, headers):
    _post(client, clock, headers, "olga")
    newest = _post(client, clock, headers, "nick")
    assert _most_active(client, headers["mary"]) == [newest]


def test_more_reactions_beats_newer_post(client, clock, headers):
    older = _post(client, clock, headers, "olga")
    _post(client, clock, headers, "nick")  # newer, but no reactions
    react(client, headers["mary"], older, "like")
    assert _most_active(client, headers["nestor"]) == [older]


def test_dislikes_count_as_activity(client, clock, headers):
    older = _post(client, clock, headers, "olga")
    _post(client, clock, headers, "nick")
    react(client, headers["mary"], older, "dislike")
    assert _most_active(client, headers["nestor"]) == [older]


def test_comments_do_not_count_towards_activity(client, clock, headers):
    commented = _post(client, clock, headers, "olga")
    reacted = _post(client, clock, headers, "nick")
    for _ in range(3):
        comment(client, headers["mary"], commented)
    react(client, headers["mary"], reacted, "like")
    assert _most_active(client, headers["nestor"]) == [reacted]


def test_tie_on_reactions_goes_to_the_newest_post(client, clock, headers):
    older = _post(client, clock, headers, "olga")
    newer = _post(client, clock, headers, "nick")
    react(client, headers["mary"], older, "like")
    react(client, headers["mary"], newer, "like")  # both have 1
    assert _most_active(client, headers["nestor"]) == [newer]


def test_tie_on_reactions_and_time_goes_to_the_lowest_id(client, clock, headers):
    first = _post(client, clock, headers, "olga", advance=False)   # same created_at for both
    second = _post(client, clock, headers, "nick", advance=False)
    assert first < second
    react(client, headers["mary"], first, "like")
    react(client, headers["mary"], second, "like")
    assert _most_active(client, headers["nestor"]) == [first]


def test_expired_post_is_excluded_even_with_the_most_reactions(client, clock, headers):
    popular = _post(client, clock, headers, "olga", days=1)
    quiet = _post(client, clock, headers, "nick", days=30)
    for name in ("mary", "nestor"):
        react(client, headers[name], popular, "like")
    clock.advance(days=2)  # the popular post has expired
    assert _most_active(client, headers["mary"]) == [quiet]


def test_multi_topic_post_is_ranked_in_each_of_its_topics(client, clock, headers):
    both = _post(client, clock, headers, "olga", topics=["Tech", "Health"])
    assert _most_active(client, headers["nick"], "Tech") == [both]
    assert _most_active(client, headers["nick"], "Health") == [both]


def test_invalid_topic_and_missing_token_are_rejected(client, headers):
    assert client.get("/topics/Music/most-active", headers=headers["olga"]).status_code == 422
    assert client.get("/topics/Tech/most-active").status_code == 401
