# UNIT: service functions that need a database session 
# (in memory, one per test).

from datetime import datetime, timedelta

from sqlalchemy import select

from app.constants import PostStatus
from app.models import Post, User
from app.services import make_default_username, status_clause


def _user(db, username, email, n):
    user = User(username=username, email=email, pwd_hash=f"hash-{n}")  # pwd_hash is unique
    db.add(user)
    db.commit()
    return user


def test_default_username_is_the_email_part_before_the_at(db_session):
    assert make_default_username(db_session, "Olga@Example.com") == "olga"


def test_default_username_gets_a_number_when_taken(db_session):
    _user(db_session, "olga", "other@example.com", 1)
    assert make_default_username(db_session, "olga@example.com") == "olga2"
    _user(db_session, "olga2", "other2@example.com", 2)
    assert make_default_username(db_session, "olga@example.com") == "olga3"


def test_status_clause_treats_the_boundary_as_expired(db_session):
    now = datetime(2027, 1, 15, 9, 0, 0)
    author = _user(db_session, "olga", "olga@example.com", 1)
    for title, expires in (("past", now - timedelta(seconds=1)), ("at", now), ("future", now + timedelta(seconds=1))):
        db_session.add(Post(user_id=author.user_id, title=title, body="b",
                            created_at=now - timedelta(days=1), expires_at=expires))
    db_session.commit()

    live = db_session.scalars(select(Post.title).where(status_clause(PostStatus.live, now))).all()
    expired = db_session.scalars(select(Post.title).where(status_clause(PostStatus.expired, now))).all()
    assert sorted(live) == ["future"]
    assert sorted(expired) == ["at", "past"]
