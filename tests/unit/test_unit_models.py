# UNIT: the rules the DATABASE enforces by itself, 
# the safety net under the code.

from datetime import datetime, timedelta

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from app.models import Post, Reaction, User, post_topic

NOW = datetime(2027, 1, 15, 9, 0, 0)


def _user(db, username="olga", email="olga@example.com", n=1):
    user = User(username=username, email=email, pwd_hash=f"hash-{n}")
    db.add(user)
    db.commit()
    return user


def _post(db, user, created=NOW, expires=NOW + timedelta(days=1)):
    post = Post(user_id=user.user_id, title="t", body="b", created_at=created, expires_at=expires)
    db.add(post)
    db.commit()
    return post


def test_email_is_unique_ignoring_case(db_session):
    _user(db_session, email="Olga@Example.com")
    with pytest.raises(IntegrityError):
        _user(db_session, username="other", email="olga@example.COM", n=2)


def test_post_must_expire_after_it_is_created(db_session):
    author = _user(db_session)
    with pytest.raises(IntegrityError):
        _post(db_session, author, expires=NOW)  # equal is not allowed either


def test_foreign_keys_are_enforced(db_session):
    with pytest.raises(IntegrityError):
        db_session.add(Post(user_id=999, title="t", body="b", created_at=NOW, expires_at=NOW + timedelta(days=1)))
        db_session.commit()


def test_one_reaction_per_user_per_post(db_session):
    author, fan = _user(db_session), _user(db_session, "nick", "nick@example.com", 2)
    post = _post(db_session, author)
    db_session.execute(insert(Reaction).values(user_id=fan.user_id, post_id=post.post_id, type="like"))
    with pytest.raises(IntegrityError):
        db_session.execute(insert(Reaction).values(user_id=fan.user_id, post_id=post.post_id, type="dislike"))


def test_a_post_cannot_be_linked_to_the_same_topic_twice(db_session):
    post = _post(db_session, _user(db_session))
    db_session.execute(insert(post_topic).values(post_id=post.post_id, topic_id=1))
    with pytest.raises(IntegrityError):
        db_session.execute(insert(post_topic).values(post_id=post.post_id, topic_id=1))
