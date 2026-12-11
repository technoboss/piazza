# API: creating and browsing posts.

from datetime import timedelta

import pytest

from helpers import browse, iso, make_post


@pytest.fixture
def olga(client, headers):
    return headers["olga"]


def test_author_comes_from_the_token_not_the_request(client, clock, headers):
    response = client.post("/posts", headers=headers["olga"], json={
        "title": "t", "body": "b", "topics": ["Tech"], "user_id": 999,  # an attempt to post as someone else
        "expires_at": iso(clock.now + timedelta(days=1)),
    })
    assert response.status_code == 201 and response.json()["author"]["username"] == "olga"


def test_invalid_post_input_is_rejected_with_422(client, clock, olga):
    future = iso(clock.now + timedelta(days=1))
    good = {"title": "t", "body": "b", "topics": ["Tech"], "expires_at": future}
    bad_changes = [
        {"title": "   "}, {"body": ""}, {"topics": []}, {"topics": ["Music"]},
        {"expires_at": "2030-01-01T00:00:00"},  # no timezone
    ]
    for change in bad_changes:
        assert client.post("/posts", headers=olga, json={**good, **change}).status_code == 422, change
    missing_title = {k: v for k, v in good.items() if k != "title"}
    assert client.post("/posts", headers=olga, json=missing_title).status_code == 422


def test_expiry_in_the_past_or_exactly_now_is_rejected(client, clock, olga):
    assert make_post(client, olga, "Tech", clock.now - timedelta(seconds=1)).status_code == 422
    assert make_post(client, olga, "Tech", clock.now).status_code == 422
    assert make_post(client, olga, "Tech", clock.now + timedelta(seconds=1)).status_code == 201


def test_multi_topic_post_appears_under_each_of_its_topics(client, clock, olga):
    post_id = make_post(client, olga, ["Tech", "Health"], clock.now + timedelta(days=1)).json()["post_id"]
    for topic in ("Tech", "Health"):
        assert [p["post_id"] for p in browse(client, olga, topic=topic).json()] == [post_id]
    assert browse(client, olga, topic="Sport").json() == []


def test_browsing_lists_newest_first_and_supports_paging(client, clock, olga):
    ids = []
    for n in range(3):
        ids.append(make_post(client, olga, "Tech", clock.now + timedelta(days=1), title=f"post {n}").json()["post_id"])
        clock.advance(minutes=1)
    assert [p["post_id"] for p in browse(client, olga, topic="Tech").json()] == ids[::-1]
    assert [p["post_id"] for p in browse(client, olga, topic="Tech", limit=1, offset=1).json()] == [ids[1]]


def test_reading_one_post_and_a_missing_post(client, clock, olga):
    post_id = make_post(client, olga, "Tech", clock.now + timedelta(days=1)).json()["post_id"]
    assert client.get(f"/posts/{post_id}", headers=olga).status_code == 200
    assert client.get("/posts/9999", headers=olga).status_code == 404


def test_invalid_topic_or_status_filter_is_rejected(client, olga):
    assert browse(client, olga, topic="Music").status_code == 422
    assert browse(client, olga, status="Finished").status_code == 422


def test_the_four_topics_are_listed(client, olga):
    names = sorted(t["name"] for t in client.get("/topics", headers=olga).json())
    assert names == ["Health", "Politics", "Sport", "Tech"]
