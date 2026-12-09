from app.models import User

# A valid registration payload reused by the tests below.
VALID = {"username": "alice", "email": "alice@example.com", "password": "S3cret-pass"}


def test_register_success(client):
    # A valid payload creates the user: 201 Created, with the public fields returned.
    response = client.post("/auth/register", json=VALID)
    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "alice"
    assert body["email"] == "alice@example.com"
    assert "user_id" in body and "registered_at" in body


def test_register_response_hides_password_and_hash(client):
    # The response must never contain the password or its hash.
    body = client.post("/auth/register", json=VALID).json()
    assert "password" not in body
    assert "pwd_hash" not in body
    assert "S3cret-pass" not in str(body)


def test_password_is_stored_hashed(client, db_session):
    # Look inside the database: the stored value must be an argon2 hash,
    # not the plaintext password.
    client.post("/auth/register", json=VALID)
    user = db_session.query(User).filter_by(username="alice").one()
    assert user.pwd_hash != "S3cret-pass"
    assert user.pwd_hash.startswith("$argon2")


def test_duplicate_email_rejected_case_insensitive(client):
    # Same email in a different case, with a new username, is still a duplicate: 409.
    client.post("/auth/register", json=VALID)
    other = {**VALID, "username": "bob", "email": "ALICE@example.com"}
    response = client.post("/auth/register", json=other)
    assert response.status_code == 409


def test_duplicate_username_rejected(client):
    # Same username with a different email is rejected: 409.
    client.post("/auth/register", json=VALID)
    other = {**VALID, "email": "other@example.com"}
    response = client.post("/auth/register", json=other)
    assert response.status_code == 409


def test_invalid_email_rejected(client):
    # Pydantic rejects a malformed email before the endpoint code runs: 422.
    response = client.post("/auth/register", json={**VALID, "email": "not-an-email"})
    assert response.status_code == 422


def test_short_password_rejected(client):
    # Passwords under 8 characters fail validation: 422.
    response = client.post("/auth/register", json={**VALID, "password": "short"})
    assert response.status_code == 422


def test_missing_field_rejected(client):
    # A request without email and password fails validation: 422.
    response = client.post("/auth/register", json={"username": "alice"})
    assert response.status_code == 422


# ----------------- username is optional -----------------------------------
# When it is left out, it is the part of the email before the @,
# never the whole email, because the username is public on every post.

def register_without_username(client, email):
    return client.post("/auth/register", json={"email": email, "password": "example-test-password"})


def test_register_with_only_email_and_password(client):
    # The exact body from the API contract. No username is sent.
    response = register_without_username(client, "olga@example.com")
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "olga@example.com"
    assert body["username"] == "olga"  # the part before the @


def test_default_username_is_never_the_email(client):
    body = register_without_username(client, "olga@example.com").json()
    assert "@" not in body["username"]


def test_default_username_is_stored(client, db_session):
    register_without_username(client, "olga@example.com")
    user = db_session.query(User).filter_by(email="olga@example.com").one()
    assert user.username == "olga"


def test_default_username_is_lowercase(client):
    assert register_without_username(client, "Olga.Smith@example.com").json()["username"] == "olga.smith"


def test_taken_default_username_gets_a_number(client):
    # olga@one.com and olga@two.com are different people who both default to "olga".
    names = [register_without_username(client, f"olga@{d}.com").json()["username"] for d in ("one", "two", "three")]
    assert names == ["olga", "olga2", "olga3"]


def test_default_username_skips_a_name_someone_chose(client):
    # A user who CHOSE the name "olga" keeps it; the next "olga" is numbered.
    client.post("/auth/register", json={"username": "olga", "email": "first@example.com", "password": "example-test-password"})
    assert register_without_username(client, "olga@example.com").json()["username"] == "olga2"


def test_very_long_email_name_stays_within_the_limit(client):
    first = register_without_username(client, "a" * 60 + "@example.com").json()["username"]
    second = register_without_username(client, "a" * 60 + "@other.com").json()["username"]
    assert len(first) <= 50 and len(second) <= 50 and first != second


def test_explicit_username_is_kept(client):
    body = client.post("/auth/register", json=VALID).json()
    assert body["username"] == "alice"


def test_explicit_username_already_taken_is_still_a_conflict(client):
    # Only a username the client CHOOSE can conflict. A generated one is numbered instead.
    client.post("/auth/register", json=VALID)
    other = {**VALID, "email": "other@example.com"}  # same explicit username "alice"
    assert client.post("/auth/register", json=other).status_code == 409


def test_duplicate_email_without_username_rejected(client):
    assert register_without_username(client, "olga@example.com").status_code == 201
    assert register_without_username(client, "OLGA@example.com").status_code == 409


def test_too_short_username_rejected(client):
    assert client.post("/auth/register", json={**VALID, "username": "ab"}).status_code == 422


def test_register_with_only_email_and_password_can_log_in(client):
    creds = {"email": "olga@example.com", "password": "example-test-password"}
    client.post("/auth/register", json=creds)
    assert client.post("/auth/login", json=creds).status_code == 200


def test_post_author_does_not_show_the_email(client):
    # The privacy point: a post by someone without a username shows "olga", not the email.
    from datetime import datetime, timedelta, timezone
    creds = {"email": "olga@example.com", "password": "example-test-password"}
    client.post("/auth/register", json=creds)
    token = client.post("/auth/login", json=creds).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    post = client.post("/posts", json={"title": "T", "body": "B", "topics": ["Tech"], "expires_at": expires}, headers=headers).json()
    assert post["author"]["username"] == "olga"
    assert "olga@example.com" not in str(post)


def test_simultaneous_default_username_is_retried(client, monkeypatch):
    # Simulates the rare race: our first choice "olga" was free when we looked, but
    # someone saved it before us. The database refuses, and the retry picks "olga2".
    client.post("/auth/register", json={"username": "olga", "email": "first@example.com", "password": "example-test-password"})
    answers = iter(["olga", "olga2"])  # the first answer is already stale
    monkeypatch.setattr("app.routers.auth.make_default_username", lambda db, email: next(answers))
    response = register_without_username(client, "olga@example.com")
    assert response.status_code == 201
    assert response.json()["username"] == "olga2"