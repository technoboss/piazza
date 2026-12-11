# UNIT: the Pydantic request models. This is the validation layer: 
# bad input is stopped here, before any endpoint code runs (the API turns these errors into 422).

import pytest

from pydantic import ValidationError

from app.schemas import CommentCreate, PostCreate, ReactionIn, UserCreate, _as_utc_iso

GOOD_POST = {"title": "T", "body": "B", "topics": ["Tech"], "expires_at": "2030-01-01T00:00:00Z"}


def test_user_create_accepts_email_and_password_only():
    user = UserCreate(email="olga@example.com", password="S3cret-pass")
    assert user.username is None  # the username is optional


@pytest.mark.parametrize("data", [
    {"email": "not-an-email", "password": "S3cret-pass"},
    {"email": "a@example.com", "password": "short7!"},        # 7 characters
    {"email": "a@example.com", "password": "S3cret-pass", "username": "ab"},  # 2 characters
])
def test_user_create_rejects_bad_input(data):
    with pytest.raises(ValidationError):
        UserCreate(**data)


def test_post_create_rejects_expiry_without_timezone():
    with pytest.raises(ValidationError):
        PostCreate(**{**GOOD_POST, "expires_at": "2030-01-01T00:00:00"})


def test_post_create_converts_offset_expiry_to_naive_utc():
    post = PostCreate(**{**GOOD_POST, "expires_at": "2030-01-01T02:00:00+02:00"})
    assert post.expires_at.isoformat() == "2030-01-01T00:00:00"  # same instant, in UTC


@pytest.mark.parametrize("change", [
    {"title": "   "},          # blank title
    {"body": ""},              # empty body
    {"topics": []},            # at least one topic
    {"topics": ["Music"]},     # not one of the four topics
])
def test_post_create_rejects_bad_fields(change):
    with pytest.raises(ValidationError):
        PostCreate(**{**GOOD_POST, **change})


def test_post_create_removes_duplicate_topics():
    post = PostCreate(**{**GOOD_POST, "topics": ["Tech", "Health", "Tech"]})
    assert [t.value for t in post.topics] == ["Tech", "Health"]


def test_comment_create_rejects_whitespace_and_trims_text():
    with pytest.raises(ValidationError):
        CommentCreate(body="   ")
    assert CommentCreate(body="  hello  ").body == "hello"


@pytest.mark.parametrize("value", ["love", "LIKE", ""])
def test_reaction_accepts_only_lowercase_like_or_dislike(value):
    with pytest.raises(ValidationError):
        ReactionIn(value=value)
    assert ReactionIn(value="dislike").value.value == "dislike"


def test_timestamps_are_written_in_utc_with_z():
    from datetime import datetime
    assert _as_utc_iso(datetime(2027, 1, 15, 9, 0, 0)) == "2027-01-15T09:00:00Z"
