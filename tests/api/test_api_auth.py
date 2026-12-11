# API: authentication cases (duplicate registration, bad login,
# invalid and expired tokens, invalid input). Complement TC01 to TC03.

from datetime import timedelta

import pytest

from app.security import create_access_token
from helpers import PASSWORD, bearer, login, register


def test_duplicate_email_is_rejected(client):
    assert register(client, "olga").status_code == 201
    response = client.post("/auth/register", json={"username": "other", "email": "olga@example.com", "password": PASSWORD})
    assert response.status_code == 409


def test_duplicate_email_is_rejected_ignoring_case(client):
    register(client, "olga")
    response = client.post("/auth/register", json={"username": "other", "email": "OLGA@Example.com", "password": PASSWORD})
    assert response.status_code == 409


def test_duplicate_username_is_rejected(client):
    register(client, "olga")
    response = client.post("/auth/register", json={"username": "olga", "email": "different@example.com", "password": PASSWORD})
    assert response.status_code == 409


def test_wrong_password_and_unknown_email_give_the_same_401(client):
    register(client, "olga")
    wrong_password = login(client, "olga", "not-the-password")
    unknown_email = login(client, "nobody")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()  # the API does not reveal which part was wrong


def test_invalid_registration_input_is_rejected_with_422(client):
    bad_bodies = [
        {"email": "not-an-email", "password": PASSWORD},
        {"email": "a@example.com", "password": "short"},
        {"email": "a@example.com", "password": PASSWORD, "username": "ab"},
        {"password": PASSWORD},  # no email
    ]
    for body in bad_bodies:
        assert client.post("/auth/register", json=body).status_code == 422, body


def test_login_must_be_json_not_a_form(client):
    register(client, "olga")
    response = client.post("/auth/login", data={"username": "olga@example.com", "password": PASSWORD})
    assert response.status_code == 422


def test_garbage_token_is_rejected(client):
    response = client.get("/auth/me", headers=bearer("this.is.not-a-token"))
    assert response.status_code == 401 and response.json()["detail"] == "Invalid token"


def test_expired_token_is_rejected(client):
    user_id = register(client, "olga").json()["user_id"]
    expired = create_access_token(user_id, expires_delta=timedelta(seconds=-5))
    response = client.get("/auth/me", headers=bearer(expired))
    assert response.status_code == 401 and response.json()["detail"] == "Token expired"


def test_valid_token_for_a_user_that_does_not_exist_is_rejected(client):
    ghost = create_access_token(9999)  # correctly signed, but nobody has this id
    assert client.get("/auth/me", headers=bearer(ghost)).status_code == 401


def test_non_bearer_scheme_is_rejected(client):
    assert client.get("/auth/me", headers={"Authorization": "Basic b2xnYTpwdw=="}).status_code == 401


def test_valid_token_returns_the_logged_in_user(client):
    register(client, "olga")
    token = login(client, "olga").json()["access_token"]
    me = client.get("/auth/me", headers=bearer(token)).json()
    assert me["username"] == "olga" and "pwd_hash" not in me


def test_username_defaults_to_the_email_part_and_never_leaks_the_email(client):
    created = client.post("/auth/register", json={"email": "olga@example.com", "password": PASSWORD})
    assert created.status_code == 201 and created.json()["username"] == "olga"
