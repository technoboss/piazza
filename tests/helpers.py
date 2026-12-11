
from datetime import datetime

from sqlalchemy import create_engine, event

PASSWORD = "S3cret-pass"


def iso(moment: datetime) -> str:
    """Naive UTC datetime -> the 'Z' timestamp the API expects."""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def register(client, name: str, password: str = PASSWORD):
    return client.post(
        "/auth/register",
        json={"username": name, "email": f"{name}@example.com", "password": password},
    )


def login(client, name: str, password: str = PASSWORD):
    return client.post("/auth/login", json={"email": f"{name}@example.com", "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def make_post(client, headers, topics, expires_at: datetime, title="A post", body="Some text"):
    if isinstance(topics, str):
        topics = [topics]
    return client.post(
        "/posts",
        headers=headers,
        json={"title": title, "body": body, "topics": list(topics), "expires_at": iso(expires_at)},
    )


def react(client, headers, post_id: int, value: str):
    return client.put(f"/posts/{post_id}/reaction", headers=headers, json={"value": value})


def comment(client, headers, post_id: int, body: str = "A comment"):
    return client.post(f"/posts/{post_id}/comments", headers=headers, json={"body": body})


def browse(client, headers, **params):
    return client.get("/posts", headers=headers, params=params)


def make_engine(url: str, **kwargs):
    """Build an engine with SQLite foreign keys switched on (they are off by default)."""
    engine = create_engine(url, connect_args={"check_same_thread": False}, **kwargs)

    @event.listens_for(engine, "connect")
    def _foreign_keys_on(dbapi_connection, connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys = ON")

    return engine
