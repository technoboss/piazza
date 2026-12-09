
from datetime import datetime, timezone

from typing import Annotated, Literal  

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PlainSerializer, field_validator  

from app.constants import ReactionType, TopicName  


# Every timestamp the API RETURNS is shown in UTC with an explicit
# "Z", for example 2030-01-01T00:00:00Z. Inside the app and the database times are
# naive UTC, so this type adds the missing UTC marker just before sending.
def _as_utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[datetime, PlainSerializer(_as_utc_iso, return_type=str, when_used="json")]


class UserCreate(BaseModel):
    """What the client sends to register. Invalid input gets a 422 before our code runs."""

    model_config = ConfigDict(json_schema_extra={  
        "examples": [{"email": "olga@example.com", "password": "example-test-password"}]
    })

    username: str | None = Field(
        default=None, min_length=3, max_length=50,
        description="Optional display name, 3 to 50 characters. When left out, it is the part of the email before the @, with a number added if that name is taken.",
    )
    email: EmailStr = Field(description="Must be unique. Compared without regard to case.")  # needs email-validator
    password: str = Field(min_length=8, max_length=128, description="8 to 128 characters.")


class LoginRequest(BaseModel):
    """What the client sends to log in."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{"email": "olga@example.com", "password": "example-test-password"}]
    })

    email: EmailStr = Field(description="The email address used to register. Not case sensitive.")
    password: str = Field(min_length=1, max_length=128, description="The account password.")  


class ErrorOut(BaseModel):
    detail: str
    model_config = ConfigDict(json_schema_extra={"examples": [{"detail": "Post not found"}]})


class UserOut(BaseModel):
    """What the API returns. No password or hash field, so neither can leak."""
    model_config = ConfigDict(from_attributes=True, json_schema_extra={  
        "examples": [{"user_id": 1, "username": "olga", "email": "olga@example.com",
                      "registered_at": "2027-01-15T09:30:00Z"}]
    }) 

    user_id: int
    username: str
    email: EmailStr
    registered_at: UTCDateTime  


class Token(BaseModel):
    """Returned by a successful login."""
    model_config = ConfigDict(json_schema_extra={ 
        "examples": [{"access_token": "eyJhbGciOiJIUzI1NiIs...", "token_type": "bearer", "expires_in": 3600}]
    })

    access_token: str = Field(description="Send it as: Authorization: Bearer <access_token>")
    token_type: str = "bearer"
    expires_in: int = Field(description="Lifetime in seconds")


# =======================  posts and topics =======================

def _require_text(value: str) -> str:
    """Reject empty or whitespace-only text; store the trimmed version."""
    value = value.strip()
    if not value:
        raise ValueError("must contain non-whitespace text")
    return value


class PostCreate(BaseModel):
    """What the client sends to create a post. There is deliberately NO user_id,
    post_id or created_at field: the server decides those (author comes from the token)."""
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "title": "Cloud computing discussion",
            "body": "What are the advantages of containers?",
            "topics": ["Tech"],
            "expires_at": "2027-06-01T12:00:00Z",
        }]
    })

    title: str = Field(max_length=200, description="Not blank. Up to 200 characters.")
    body: str = Field(max_length=10_000, description="Not blank. Up to 10,000 characters.")
    topics: list[TopicName] = Field(min_length=1, description="One or more of Politics, Health, Sport, Tech.")
    expires_at: datetime = Field(description="Must be in the future and include a timezone, for example ...Z.")

    @field_validator("title", "body")
    @classmethod
    def not_blank(cls, v: str) -> str:
        return _require_text(v)

    @field_validator("topics")
    @classmethod
    def unique_topics(cls, v: list[TopicName]) -> list[TopicName]:
        return list(dict.fromkeys(v))  # drop duplicates, keep order

    @field_validator("expires_at")
    @classmethod
    def to_naive_utc(cls, v: datetime) -> datetime:
        # A time WITHOUT a timezone is refused (422), because
        # we cannot know what clock it was written on. A time WITH a timezone
        # ("...Z" or "+01:00") is converted to UTC, then tzinfo is dropped so it
        # matches the naive UTC the database stores and returns.
        if v.tzinfo is None:
            raise ValueError("expires_at must include a timezone, for example 2030-01-01T00:00:00Z")
        return v.astimezone(timezone.utc).replace(tzinfo=None)


class AuthorOut(BaseModel):
    """Public view of an author: no email, no hash.""" 
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    username: str


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, json_schema_extra={
        "examples": [{"comment_id": 1, "author": {"user_id": 2, "username": "bob"},
                      "body": "Containers also make deployment repeatable.",
                      "created_at": "2027-01-15T10:00:00Z"}]
    })

    comment_id: int
    author: AuthorOut
    body: str
    created_at: UTCDateTime 


class TopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, json_schema_extra={
        "examples": [{"topic_id": 4, "name": "Tech", "description": "Software, hardware and the internet"}]
    })

    topic_id: int
    name: str
    description: str


class PostOut(BaseModel):
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "post_id": 1,
            "author": {"user_id": 1, "username": "olga"},
            "title": "Cloud computing discussion",
            "body": "What are the advantages of containers?",
            "topics": ["Tech"],
            "created_at": "2027-01-15T09:30:00Z",
            "expires_at": "2027-06-01T12:00:00Z",
            "status": "Live",
            "likes": 1,
            "dislikes": 0,
            "comments": [],
        }]
    })

    post_id: int
    author: AuthorOut
    title: str
    body: str
    topics: list[str]
    created_at: UTCDateTime  # returned as UTC with Z
    expires_at: UTCDateTime  # returned as UTC with Z
    status: Literal["Live", "Expired"]  # computed from expires_at, never stored
    likes: int
    dislikes: int
    comments: list[CommentOut]


# =========================== reactions and comments =======================

class ReactionIn(BaseModel):
    """What the client sends to react. Only the value: the user comes from the token
    and the post comes from the URL, so neither can be faked in the body."""
    model_config = ConfigDict(json_schema_extra={"examples": [{"value": "like"}]})  

    value: ReactionType = Field(description='Either "like" or "dislike", in lowercase.')


class CommentCreate(BaseModel):
    """What the client sends to comment. No user_id or created_at field on purpose."""
    model_config = ConfigDict(json_schema_extra={"examples": [{"body": "A comment"}]})  

    body: str = Field(max_length=2_000, description="Not blank. Up to 2,000 characters.")

    @field_validator("body")
    @classmethod
    def not_blank(cls, v: str) -> str:
        return _require_text(v)  