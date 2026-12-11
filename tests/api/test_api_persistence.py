# API: stored data must survive closing and reopening the application against the
# SAME database file. Here tests use a file, not memory.

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.seed import seed_topics
from helpers import bearer, comment, login, make_engine, register, react

FAR_FUTURE = "2999-01-01T00:00:00Z"


def _open_app(db_file):
    """'Start the application' on a database file: engine, tables, topics, client."""
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)  # what the app's startup does
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with factory() as session:
        seed_topics(session)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    return engine, TestClient(app)


def test_data_survives_closing_and_reopening_the_app(tmp_path):
    db_file = tmp_path / "piazza-test.db"

    # First run: register, log in, post, react and comment, then shut everything down.
    engine, client = _open_app(db_file)
    register(client, "olga")
    register(client, "nick")
    olga = bearer(login(client, "olga").json()["access_token"])
    nick = bearer(login(client, "nick").json()["access_token"])
    post_id = client.post("/posts", headers=olga, json={
        "title": "survives", "body": "restart", "topics": ["Tech"], "expires_at": FAR_FUTURE}).json()["post_id"]
    react(client, nick, post_id, "like")
    comment(client, nick, post_id, "still here")
    old_token = olga["Authorization"]
    engine.dispose()  # the first "application" is closed
    app.dependency_overrides.clear()
    assert db_file.exists() and db_file.stat().st_size > 0

    # Second run: a brand new engine on the same file.
    engine2, client2 = _open_app(db_file)
    try:
        assert login(client2, "olga").status_code == 200  # the account and password survived
        post = client2.get(f"/posts/{post_id}", headers={"Authorization": old_token}).json()  # old token still valid
        assert post["title"] == "survives" and post["likes"] == 1
        assert [c["body"] for c in post["comments"]] == ["still here"]
        topics = client2.get("/topics", headers={"Authorization": old_token}).json()
        assert len(topics) == 4  # seeding twice did not duplicate the topics
    finally:
        engine2.dispose()
        app.dependency_overrides.clear()
