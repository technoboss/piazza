# Tests for GET /topics/{topic}/most-active.
# Cast: alice (auth_headers) writes posts. 
# Bob, carol and dave react and comment.
# Authors cannot react to their own posts, so we need several other users.
# ========================================================================
from datetime import datetime, timedelta, timezone

from app.models import Post
from app.utils import utcnow


def iso_future(hours=24):
    """A timezone-aware expiry in the future, written the way a client should send it."""
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def make_user(client, name):
    """Register and log in a user, and return the Authorization header."""
    creds = {"username": name, "email": f"{name}@example.com", "password": "S3cret-pass"}
    client.post("/auth/register", json=creds)
    response = client.post("/auth/login", json={"email": creds["email"], "password": creds["password"]}) 
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_post(client, headers, title="Post", topics=("Tech",)):
    body = {"title": title, "body": "text", "topics": list(topics), "expires_at": iso_future()}
    return client.post("/posts", json=body, headers=headers).json()["post_id"]


def react(client, headers, post_id, kind="like"):
    return client.put(f"/posts/{post_id}/reaction", json={"value": kind}, headers=headers)


def most_active(client, headers, topic="Tech"):
    return client.get(f"/topics/{topic}/most-active", headers=headers)


def set_created(db, post_id, when):
    """Set a post's created_at directly. The API always uses 'now', so ties on time
    can only be built by writing to the database."""
    db.get(Post, post_id).created_at = when
    db.commit()


def expire(db, post_id):
    """Push a post into the past (the API itself refuses past dates)."""
    post = db.get(Post, post_id)
    post.created_at = utcnow() - timedelta(days=2)
    post.expires_at = utcnow() - timedelta(days=1)
    db.commit()


# ============================ empty answers ============================

def test_topic_with_no_posts_returns_empty_list(client, auth_headers):
    response = most_active(client, auth_headers)
    assert response.status_code == 200
    assert response.json() == []


def test_topic_with_only_expired_posts_returns_empty_list(client, db_session, auth_headers, other_auth_headers):
    post_id = make_post(client, auth_headers)
    react(client, other_auth_headers, post_id)
    expire(db_session, post_id)
    assert most_active(client, auth_headers).json() == []


def test_posts_in_other_topics_are_ignored(client, auth_headers):
    make_post(client, auth_headers, topics=("Sport",))
    assert most_active(client, auth_headers, "Tech").json() == []


# ============================ the answer is a list of one ============================

def test_result_is_a_list_with_exactly_one_post(client, auth_headers):
    make_post(client, auth_headers, "A")
    make_post(client, auth_headers, "B")
    body = most_active(client, auth_headers).json()
    assert isinstance(body, list)
    assert len(body) == 1


def test_result_has_the_full_post_shape(client, auth_headers, other_auth_headers):
    post_id = make_post(client, auth_headers, "Shape")
    react(client, other_auth_headers, post_id, "like")
    client.post(f"/posts/{post_id}/comments", json={"body": "hi"}, headers=other_auth_headers)
    post = most_active(client, auth_headers).json()[0]
    assert post["post_id"] == post_id
    assert post["status"] == "Live"
    assert post["likes"] == 1 and post["dislikes"] == 0
    assert len(post["comments"]) == 1
    alice = client.get("/auth/me", headers=auth_headers).json()["username"]  


# ============================ activity = likes + dislikes ============================

def test_post_with_most_reactions_wins(client, auth_headers, other_auth_headers):
    carol = make_user(client, "carol")
    quiet = make_post(client, auth_headers, "Quiet")
    busy = make_post(client, auth_headers, "Busy")
    react(client, other_auth_headers, quiet)
    react(client, other_auth_headers, busy)
    react(client, carol, busy)
    assert most_active(client, auth_headers).json()[0]["post_id"] == busy


def test_dislikes_count_as_activity(client, auth_headers, other_auth_headers):
    carol = make_user(client, "carol")
    one_like = make_post(client, auth_headers, "One like")
    two_dislikes = make_post(client, auth_headers, "Two dislikes")
    react(client, other_auth_headers, one_like, "like")
    react(client, other_auth_headers, two_dislikes, "dislike")
    react(client, carol, two_dislikes, "dislike")
    assert most_active(client, auth_headers).json()[0]["post_id"] == two_dislikes


def test_likes_and_dislikes_are_added_together(client, auth_headers, other_auth_headers):
    carol, dave = make_user(client, "carol"), make_user(client, "dave")
    mixed = make_post(client, auth_headers, "Mixed")  # 1 like + 1 dislike = 2
    liked = make_post(client, auth_headers, "Liked")  # 1 like = 1
    react(client, other_auth_headers, mixed, "like")
    react(client, carol, mixed, "dislike")
    react(client, dave, liked, "like")
    assert most_active(client, auth_headers).json()[0]["post_id"] == mixed


def test_comments_do_not_count_as_activity(client, auth_headers, other_auth_headers):
    commented = make_post(client, auth_headers, "Many comments, no reactions")
    reacted = make_post(client, auth_headers, "One reaction")
    for i in range(5):
        client.post(f"/posts/{commented}/comments", json={"body": f"c{i}"}, headers=other_auth_headers)
    react(client, other_auth_headers, reacted)
    assert most_active(client, auth_headers).json()[0]["post_id"] == reacted


def test_switching_a_reaction_still_counts_once(client, auth_headers, other_auth_headers):
    carol = make_user(client, "carol")
    switcher = make_post(client, auth_headers, "Switched")
    other = make_post(client, auth_headers, "Other")
    react(client, other_auth_headers, switcher, "like")
    react(client, other_auth_headers, switcher, "dislike")  # replaces the like: still ONE row
    react(client, other_auth_headers, other, "like")
    react(client, carol, other, "like")
    assert most_active(client, auth_headers).json()[0]["post_id"] == other


# ============================ zero reactions ============================

def test_live_post_with_zero_reactions_can_be_most_active(client, auth_headers):
    post_id = make_post(client, auth_headers, "Nobody reacted")
    body = most_active(client, auth_headers).json()
    assert [p["post_id"] for p in body] == [post_id]
    assert body[0]["likes"] == 0 and body[0]["dislikes"] == 0


# ============================ tie-breaks ============================

def test_tie_on_reactions_newest_post_wins(client, db_session, auth_headers):
    older = make_post(client, auth_headers, "Older")
    newer = make_post(client, auth_headers, "Newer")
    set_created(db_session, older, utcnow() - timedelta(hours=2))
    set_created(db_session, newer, utcnow() - timedelta(hours=1))
    assert most_active(client, auth_headers).json()[0]["post_id"] == newer


def test_tie_on_reactions_and_time_lowest_id_wins(client, db_session, auth_headers):
    first = make_post(client, auth_headers, "First")
    second = make_post(client, auth_headers, "Second")
    same_time = utcnow() - timedelta(hours=1)
    set_created(db_session, first, same_time)
    set_created(db_session, second, same_time)
    assert first < second
    assert most_active(client, auth_headers).json()[0]["post_id"] == first


def test_more_reactions_beats_being_newer(client, db_session, auth_headers, other_auth_headers):
    older_busy = make_post(client, auth_headers, "Older but busy")
    newer_quiet = make_post(client, auth_headers, "Newer but quiet")
    set_created(db_session, older_busy, utcnow() - timedelta(hours=5))
    react(client, other_auth_headers, older_busy)
    assert most_active(client, auth_headers).json()[0]["post_id"] == older_busy


# ============================ live only ============================

def test_expired_post_is_ignored_even_with_most_reactions(client, db_session, auth_headers, other_auth_headers):
    carol = make_user(client, "carol")
    popular = make_post(client, auth_headers, "Popular but expired")
    live = make_post(client, auth_headers, "Live")
    react(client, other_auth_headers, popular)
    react(client, carol, popular)
    expire(db_session, popular)
    assert most_active(client, auth_headers).json()[0]["post_id"] == live


def test_post_stops_being_most_active_when_it_expires(client, db_session, auth_headers, other_auth_headers):
    winner = make_post(client, auth_headers, "Winner")
    runner_up = make_post(client, auth_headers, "Runner up")
    react(client, other_auth_headers, winner)
    assert most_active(client, auth_headers).json()[0]["post_id"] == winner
    expire(db_session, winner)
    assert most_active(client, auth_headers).json()[0]["post_id"] == runner_up


# ============================ topics ============================

def test_multi_topic_post_competes_in_each_topic(client, auth_headers, other_auth_headers):
    both = make_post(client, auth_headers, "Both", topics=("Tech", "Health"))
    react(client, other_auth_headers, both)
    assert most_active(client, auth_headers, "Tech").json()[0]["post_id"] == both
    assert most_active(client, auth_headers, "Health").json()[0]["post_id"] == both


def test_each_topic_has_its_own_winner(client, auth_headers, other_auth_headers):
    tech = make_post(client, auth_headers, "Tech post", topics=("Tech",))
    sport = make_post(client, auth_headers, "Sport post", topics=("Sport",))
    react(client, other_auth_headers, sport)
    assert most_active(client, auth_headers, "Tech").json()[0]["post_id"] == tech
    assert most_active(client, auth_headers, "Sport").json()[0]["post_id"] == sport


def test_unknown_topic_is_rejected(client, auth_headers):
    assert most_active(client, auth_headers, "Cooking").status_code == 422


def test_topic_name_is_case_sensitive(client, auth_headers):
    assert most_active(client, auth_headers, "tech").status_code == 422


# ============================ access ============================

def test_most_active_needs_a_token(client):
    assert client.get("/topics/Tech/most-active").status_code == 401


def test_existing_topics_list_still_works(client, auth_headers):
    # The new route must not break GET /topics.
    response = client.get("/topics", headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()) == 4