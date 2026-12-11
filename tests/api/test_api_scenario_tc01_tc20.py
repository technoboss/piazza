# API: the twenty required scenario steps, one test each (TC01 to TC20).
# Names start with the TC number, so the test matrix maps them one to one.

from datetime import timedelta

from helpers import PASSWORD, browse, comment, login, make_post, react, register


def _by_title(posts, title):
    return next(p for p in posts if p["title"] == title)


def test_tc01_four_users_register(client):
    for name in ("olga", "nick", "mary", "nestor"):
        response = register(client, name)
        assert response.status_code == 201
        body = response.json()
        assert body["username"] == name and body["email"] == f"{name}@example.com"
        assert "password" not in body and "pwd_hash" not in body  # nothing secret is returned


def test_tc02_four_users_log_in_and_get_tokens(client, users):
    for name in users:
        response = login(client, name)
        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer" and body["access_token"] and body["expires_in"] > 0


def test_tc03_request_without_token_is_rejected(client, headers):
    response = client.post("/posts", json={"title": "t", "body": "b", "topics": ["Tech"], "expires_at": "2030-01-01T00:00:00Z"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"
    assert client.get("/posts").status_code == 401  # browsing needs a token too


def test_tc04_olga_creates_a_tech_post_with_expiry(client, clock, headers):
    expires = clock.now + timedelta(days=30)
    response = make_post(client, headers["olga"], "Tech", expires, title="olga tech post")
    assert response.status_code == 201
    post = response.json()
    assert post["author"]["username"] == "olga"
    assert post["topics"] == ["Tech"] and post["status"] == "Live"
    assert post["expires_at"] == expires.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_tc05_nick_creates_another_tech_post(client, tech_posts):
    assert tech_posts["nick"] != tech_posts["olga"]


def test_tc06_mary_creates_another_tech_post(client, headers, tech_posts):
    post = client.get(f"/posts/{tech_posts['mary']}", headers=headers["mary"]).json()
    assert post["author"]["username"] == "mary" and post["topics"] == ["Tech"]


def test_tc07_tech_browsing_shows_three_posts_with_no_activity(client, headers, tech_posts):
    posts = browse(client, headers["olga"], topic="Tech").json()
    assert len(posts) == 3
    for post in posts:
        assert (post["likes"], post["dislikes"], post["comments"]) == (0, 0, [])


def test_tc08_nick_and_olga_like_marys_post(client, headers, tech_posts):
    for name in ("nick", "olga"):
        response = react(client, headers[name], tech_posts["mary"], "like")
        assert response.status_code == 200
    assert response.json()["likes"] == 2


def test_tc09_nestor_likes_nicks_post_and_dislikes_marys(client, headers, tech_posts):
    assert react(client, headers["nestor"], tech_posts["nick"], "like").status_code == 200
    response = react(client, headers["nestor"], tech_posts["mary"], "dislike")
    assert response.status_code == 200 and response.json()["dislikes"] == 1


def test_tc10_counts_show_mary_2_likes_1_dislike_and_nick_1_like(client, headers, tech_posts, reacted):
    posts = browse(client, headers["olga"], topic="Tech").json()
    mary, nick = _by_title(posts, "mary tech post"), _by_title(posts, "nick tech post")
    assert (mary["likes"], mary["dislikes"]) == (2, 1)
    assert (nick["likes"], nick["dislikes"]) == (1, 0)


def test_tc11_mary_cannot_like_her_own_post(client, headers, tech_posts, reacted):
    response = react(client, headers["mary"], tech_posts["mary"], "like")
    assert response.status_code == 403
    mary = client.get(f"/posts/{tech_posts['mary']}", headers=headers["mary"]).json()
    assert mary["likes"] == 2  # unchanged


def test_tc12_nick_and_olga_each_add_two_comments_to_marys_post(client, headers, tech_posts, commented):
    mary = client.get(f"/posts/{tech_posts['mary']}", headers=headers["mary"]).json()
    authors = [c["author"]["username"] for c in mary["comments"]]
    assert sorted(authors) == ["nick", "nick", "olga", "olga"]


def test_tc13_browsing_returns_correct_counts_and_comments(client, headers, tech_posts, reacted, commented):
    posts = browse(client, headers["nestor"], topic="Tech").json()
    mary = _by_title(posts, "mary tech post")
    assert (mary["likes"], mary["dislikes"]) == (2, 1)
    assert [c["body"] for c in mary["comments"]] == ["nick comment 1", "nick comment 2", "olga comment 1", "olga comment 2"]
    assert _by_title(posts, "nick tech post")["comments"] == []


def test_tc14_nestor_creates_a_health_post(client, health_post, headers):
    post = client.get(f"/posts/{health_post}", headers=headers["nestor"]).json()
    assert post["topics"] == ["Health"] and post["author"]["username"] == "nestor" and post["status"] == "Live"


def test_tc15_health_browsing_returns_only_the_health_post(client, headers, tech_posts, health_post):
    posts = browse(client, headers["mary"], topic="Health").json()
    assert [p["post_id"] for p in posts] == [health_post]


def test_tc16_mary_comments_on_nestors_live_health_post(client, headers, health_post):
    response = comment(client, headers["mary"], health_post, "mary health comment")
    assert response.status_code == 201
    assert response.json()["author"]["username"] == "mary"


def test_tc17_reaction_after_expiry_is_rejected(client, clock, headers, health_commented):
    clock.advance(hours=2)  # past the Health post's expiry
    response = react(client, headers["mary"], health_commented, "like")
    assert response.status_code == 409
    assert comment(client, headers["mary"], health_commented, "too late").status_code == 409  # comments too


def test_tc18_expired_post_stays_readable_with_its_comment(client, clock, headers, health_commented):
    clock.advance(hours=2)
    response = client.get(f"/posts/{health_commented}", headers=headers["olga"])
    assert response.status_code == 200
    post = response.json()
    assert post["status"] == "Expired"
    assert [c["body"] for c in post["comments"]] == ["mary health comment"]


def test_tc19_expired_sport_browsing_is_empty_when_none_exist(client, clock, headers, health_commented):
    clock.advance(hours=2)
    assert browse(client, headers["olga"], topic="Sport", status="Expired").json() == []
    assert len(browse(client, headers["olga"], topic="Health", status="Expired").json()) == 1  # filter is per topic


def test_tc20_marys_post_is_most_active_tech_post_while_tech_stays_live(client, clock, headers, tech_posts, reacted, commented, health_commented):
    clock.advance(hours=2)  # Health post has expired, the Tech posts (30 days) have not
    live_tech = browse(client, headers["olga"], topic="Tech", status="Live").json()
    assert len(live_tech) == 3  # all three Tech posts are still live
    result = client.get("/topics/Tech/most-active", headers=headers["olga"]).json()
    assert [p["post_id"] for p in result] == [tech_posts["mary"]]
